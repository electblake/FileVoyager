"""One outstanding CPU operation, with viewport priority and idle-time dispatch."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from threading import Event
from time import monotonic

from PySide6.QtCore import QObject, QTimer

from filevoyager.activity import Job
from filevoyager.models import MEDIA_SUFFIXES, accepts


def eligible(record, ranges, orientation, ratios):
    return (not record.directory and record.name.lower().endswith(SUFFIXES)
            and accepts(record, ranges, orientation, ratios))


SUFFIXES = tuple(MEDIA_SUFFIXES)


def inventory(records, filters, cache, cancelled):
    known = {}
    total = 0
    for record in records:
        if cancelled.is_set():
            return
        if eligible(record, *filters):
            total += 1
            if record in cache:
                known[record] = cache[record]
                cache.move_to_end(record)
    return total, known, {r for r, found in known.items() if found}


class Analyzer:
    detector = None

    def __call__(self, image, load, path, cancelled):
        if self.detector is None:
            from filevoyager.retinaface import FaceDetector
            self.detector = FaceDetector()
        if not cancelled.is_set() and image is None:
            image = load(path, 192, 192)
        if not cancelled.is_set():
            return self.detector(image)


class FaceDetection(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.cache = OrderedDict()
        self.executor = self.job = self.future = None
        self.ready = self.requested = self.paused = False
        self.visible = iter(())
        self.viewport_changed = False
        self.timer = QTimer(self)
        self.timer.setInterval(12)
        self.timer.timeout.connect(self.tick)
        self.enabled = window.enable_faces.isChecked()
        window.detection.setEnabled(self.enabled)
        window.enable_faces.toggled.connect(self.toggle)
        window.detection.currentIndexChanged.connect(self.apply)
        window.files.directoryScanned.connect(self.scanned)
        window.model.orientationChanged.connect(self.refresh)
        window.views.currentChanged.connect(self.scroll)
        window.files.layoutChanged.connect(self.scroll)
        for view in (window.grid, window.details):
            view.verticalScrollBar().valueChanged.connect(self.scroll)

    def toggle(self, enabled):
        self.enabled = enabled
        w = self.window
        w.preferences.settings.setValue("detection/enabled", enabled)
        w.detection.setEnabled(enabled)
        if enabled:
            self.refresh()
        else:
            w.detection.setCurrentIndex(0)
            self.stop()
            w.model.faces.clear()
            self.visible = iter(())

    def apply(self):
        w = self.window
        if self.ready and w.detection.currentIndex() and not w.model.faces_only:
            self.capture_visible()
        w.model.set_detection(bool(w.detection.currentIndex()), w.model.faces)
        w.thumbnails.schedule()
        w.update_status()

    def leave(self):
        self.ready = False
        self.cancel("Superseded")

    def enter(self):
        self.ready = True
        self.visible = iter(())
        self.viewport_changed = False
        if self.enabled:
            self.window.model.set_detection(bool(self.window.detection.currentIndex()), set())
            self.refresh()

    def scanned(self, path):
        if self.enabled and path == self.window.files.current.path:
            self.visible = iter(())
            self.refresh()

    def refresh(self):
        if self.enabled and self.ready and self.window.files.current.loaded:
            self.cancel("Superseded")
            self.requested = True
            self.scroll()
            self.timer.start()

    def scroll(self):
        if self.enabled:
            self.resume_at = monotonic() + 0.18
            if not self.window.model.faces_only:
                self.viewport_changed = True

    def pause(self):
        self.paused = self.job.paused = not self.paused
        if not self.paused:
            self.timer.start()

    def can_stop(self):
        return True

    def stop(self):
        self.paused = False
        self.cancel("Stopped")

    def clear(self):
        self.paused = False
        self.cancel("Cleared")

    def cancel(self, outcome):
        self.requested = False
        if self.job:
            if outcome != "Cleared":
                self.cancelled.set()
            self.outcome = outcome
            self.job.ending = outcome
        if self.future is None:
            self.finish()

    def finish(self):
        self.timer.stop()
        if self.job:
            if self.outcome in ("Stopped", "Cleared") and self.total is not None and self.dirty:
                if self.window.model.faces_only:
                    self.apply()
            self.job.ending = ""
            self.job.finish(self.outcome)
            self.window.activity.unwatch(self.job)
            self.job = self.known = self.records = self.filters = None
        if not self.enabled and self.executor:
            self.executor.shutdown()
            self.executor = self.analyzer = None

    def queue_summary(self):
        if self.total is None:
            return "Counting media"
        active = int(self.future is not None)
        pending = 0 if self.outcome != "Completed" else self.total - len(self.known) - active
        return f"{self.cached:,} cached · {active} active · {pending:,} pending"

    def start(self):
        w = self.window
        self.requested = False
        if self.executor is None:
            self.executor = ThreadPoolExecutor(1, thread_name_prefix="faces")
            self.analyzer = Analyzer()
        self.job = Job("Face detection", 18, self)
        self.total = None
        self.cancelled = Event()
        self.outcome = "Completed"
        self.job.begin("Checking cache", w.current_path)
        self.job.paused = self.paused
        w.activity.watch(self.job)
        records = w.files.current.records
        self.records = iter(records)
        self.filters = w.model.size_ranges, w.model.orientation, w.model.ratios
        self.future = self.executor.submit(inventory, records, self.filters, self.cache, self.cancelled)

    def visible_records(self):
        w = self.window
        view = w.views.currentWidget()
        root = view.rootIndex()
        if view is w.grid:
            rows = view.visible_rows()
        else:
            first = max(0, view.rowAt(0))
            rows = range(first, min(first + 1 + view.viewport().height() // view.verticalHeader().defaultSectionSize(),
                                    w.model.rowCount(root)))
        for row in islice(rows, 128):
            index = w.model.index(row, 0, root)
            if index.isValid():
                yield w.model.mapToSource(index).internalPointer().record

    def capture_visible(self):
        self.visible = iter(list(self.visible_records()))
        self.viewport_changed = False

    def dispatch(self):
        w = self.window
        if self.viewport_changed:
            self.capture_visible()
        for candidates in (self.visible, islice(self.records, 256)):
            for record in candidates:
                if record in self.known or not eligible(record, *self.filters):
                    continue
                self.record = record
                path = record.path.replace("\\", "/")
                image = None
                key = w.model.keys.get(path)
                if key and (key.modified_ms, key.file_size) == (record.modified, record.size):
                    icon = w.model.cache.get(key)
                    if icon is not None:
                        image = icon.pixmap(icon.availableSizes()[0]).toImage()
                self.future = self.executor.submit(self.analyzer, image, w.thumbnails.load_image,
                                                   path, self.cancelled)
                return

    def collect(self, result):
        w = self.window
        if self.total is None:
            self.total, self.known, matches = result
            self.cached = len(self.known)
            w.model.set_detection(bool(w.detection.currentIndex()), matches)
            self.publish_at = monotonic()
            self.dirty = False
        else:
            self.known[self.record] = self.cache[self.record] = result
            if len(self.cache) > 65536:
                self.cache.popitem(last=False)
            if result:
                w.model.faces.add(self.record)
                self.dirty = True
        self.job.report("Analyzed", len(self.known) - self.cached, self.total - self.cached)
        done = len(self.known) == self.total or self.outcome == "Cleared"
        if self.dirty and (done or monotonic() >= self.publish_at):
            if w.model.faces_only:
                self.apply()
            self.publish_at = monotonic() + 0.2
            self.dirty = False
        if done:
            self.finish()

    def tick(self):
        if self.future is not None:
            if not self.future.done():
                return
            future, self.future = self.future, None
            self.timer.stop()
            result = future.result()
            if self.cancelled.is_set():
                self.finish()
            else:
                self.collect(result)
            if not self.requested and not self.job:
                return
            self.timer.start()
        w = self.window
        thumbs = w.thumbnails
        if monotonic() < self.resume_at or w.pending_restore:
            return
        if self.requested:
            self.start()
        elif self.paused:
            if self.dirty and w.model.faces_only:
                self.apply()
                self.dirty = False
            self.timer.stop()
        elif not (thumbs.enabled and not thumbs.job.paused and (
                thumbs.pending or thumbs.active or thumbs.refresh_timer.isActive())):
            self.dispatch()

    def close(self):
        self.enabled = False
        self.stop()
        if self.future is not None:
            self.future.result()
            self.future = None
            self.finish()
