from pathlib import Path
from threading import Event
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QSettings, QSignalBlocker
from PySide6.QtTest import QTest

from support import QtCase
from test_browser import image_result
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


class MediaActivityTests(QtCase):
    def setUp(self):
        self.folder = self.root / self._testMethodName
        self.folder.mkdir()
        self.other = self.root / (self.folder.name + "-other")
        self.other.mkdir()

    def open_window(self, loader=image_result):
        prefs = FolderPreferences(QSettings(str(self.folder.with_suffix(".ini")), QSettings.Format.IniFormat))
        prefs.save(str(self.folder), prefs.load(str(self.folder), False))
        w = ExplorerWindow(str(self.folder), loader, preferences=prefs)
        self.addCleanup(w.close)
        w.show()
        w.activity.show()
        self.wait_for(lambda: w.current_path and not w.pending_restore)
        return w

    def test_viewport_progress_scroll_controls_and_warm_cache(self):
        for n in range(600):
            (self.folder / f"{n:03}.jpg").touch()
        gate = Event()
        def load(path, width, height):
            gate.wait(10)
            return image_result(path, width, height)

        w = self.open_window(load)
        self.addCleanup(gate.set)
        ctrl = w.thumbnails
        row = w.activity.rows[ctrl.job]
        w.view_mode.setCurrentText("Grid")
        self.wait_for(lambda: row.isVisible() and len(ctrl.active) == 2)
        self.assertEqual(ctrl.job.sample[1:], (0, len(ctrl.pending) + 2))
        self.assertLess(len(ctrl.batch), 600)
        self.assertIn("2 active", ctrl.job.display()[0])
        bar = w.grid.verticalScrollBar()
        old = ctrl.batch.copy()
        bar.setValue(bar.maximum())
        self.wait_for(lambda: old.isdisjoint(ctrl.batch) and ctrl.pending)
        self.assertEqual(ctrl.job.sample[1:], (0, len(ctrl.pending)))
        self.assertIn("0 active", ctrl.job.display()[0])
        self.wait_for(row.isVisible)
        row.pause.click()
        gate.set()
        self.wait_for(lambda: not ctrl.active)
        self.assertTrue(ctrl.pending)
        self.assertIn("Paused", ctrl.job.display()[0])
        row.pause.click()
        self.wait_for(lambda: not ctrl.job.active and not ctrl.active)
        self.assertEqual(ctrl.job.sample[1], ctrl.job.sample[2])
        completed = ctrl.completed
        ctrl.refresh()
        self.assertFalse(ctrl.job.active)
        self.assertEqual(ctrl.completed, completed)
        self.assertLessEqual(ctrl.peak_active, 2)
        self.assertLessEqual(ctrl.peak_pending, 128)
        gate.clear()
        w.icon_size.setCurrentText("Large")
        self.wait_for(lambda: row.isVisible() and len(ctrl.active) == 2)
        row.clear.click()
        self.assertFalse(ctrl.pending)
        gate.set()
        self.wait_for(lambda: not ctrl.job.active)
        self.assertEqual(ctrl.completed, completed + 2)
        gate.clear()
        w.icon_size.setCurrentText("Small")
        self.wait_for(lambda: row.isVisible() and len(ctrl.active) == 2)
        row.stop.click()
        self.assertFalse(ctrl.job.active)
        gate.set()
        self.wait_for(lambda: not ctrl.active)
        self.assertEqual(ctrl.completed, completed + 2)
        w.activity.flush_logs()
        self.assertIn("Thumbnails · Cleared", w.activity.output.toPlainText())
        self.assertIn("Thumbnails · Stopped", w.activity.output.toPlainText())

    def test_shared_dimension_batches_and_cached_refresh(self):
        for n in range(32):
            Image.new("RGB", (20, 30)).save(self.folder / f"{n}.png")
        (self.folder / "folder.jpg").mkdir()
        (self.folder / "notes.txt").touch()
        w = self.open_window()
        job = w.model.dimension_job
        gate = Event()
        self.addCleanup(gate.set)
        calls = []
        original = Image.open
        def read(path):
            calls.append(path)
            if len(calls) > 16:
                gate.wait(10)
            return original(path)

        with patch("filevoyager.models.Image.open", read):
            w.view_mode.setCurrentText("Masonry")
            self.wait_for(lambda: job.sample[1:] == (16, 32))
            future = w.model.orientation_future
            w.orientation.setCurrentText("Landscape")
            w.orientation.setCurrentText("Portrait")
            self.assertIs(w.model.orientation_future, future)
            gate.set()
            self.wait_for(lambda: w.model.dimensions_ready)
            self.assertEqual(len(calls), 32)
            self.assertEqual(job.sample[1:], (32, 32))
            self.assertFalse(job.active)
            gate.clear()
            with QSignalBlocker(w.files.watcher):
                Image.new("RGB", (20, 30)).save(self.folder / "new.png")
                w.files.request(w.files.current, True)
                self.wait_for(lambda: job.sample[1:] == (32, 33))
                w.navigate(str(self.other))
                self.wait_for(lambda: w.current_path == str(self.other))
                self.assertFalse(job.active)
                gate.set()
                self.wait_for(lambda: w.model.orientation_future is None)
            self.assertFalse(w.model.ratios)

    def test_length_probes_only_misses_and_cancels_previous_sort(self):
        for name in ("a.mp4", "b.MOV", "notes.txt", "image.jpg"):
            (self.folder / name).touch()
        (self.folder / "folder.mp4").mkdir()
        w = self.open_window()
        job = w.files.length_job
        gate = Event()
        self.addCleanup(gate.set)
        calls = []
        def probe(record):
            calls.append(record.name)
            gate.wait(10)
            return record.size + 1

        def idle():
            return w.files.future is None and w.files.applying is None

        with patch("filevoyager.file_model.video_duration", probe):
            w.sort_property.setCurrentText("Length")
            self.wait_for(lambda: job.sample[1:] == (0, 2) and calls)
            gate.set()
            self.wait_for(idle)
            w.sort_direction.setCurrentText("Descending")
            self.wait_for(idle)
            self.assertEqual(len(calls), 2)
            gate.clear()
            with QSignalBlocker(w.files.watcher):
                (self.folder / "a.mp4").write_bytes(b"changed")
                w.files.request(w.files.current, True)
                self.wait_for(lambda: job.sample[1:] == (0, 1) and len(calls) == 3)
                w.sort_property.setCurrentText("Name")
                self.assertFalse(job.active)
                gate.set()
                self.wait_for(idle)
            self.assertEqual(calls[-1], "a.mp4")
            self.assertEqual(w.files.column, 0)
            self.assertEqual(w.files.current.records[0].name, "notes.txt")

    def test_hidden_preview_retires_active_and_restores_latest(self):
        w = self.open_window()
        dock = w.preview_dock
        first, props = Event(), Event()
        self.addCleanup(first.set)
        self.addCleanup(props.set)
        seen = []
        def load(path, width, height):
            first.wait(10)
            return image_result(path, width, height)
        def properties(path):
            seen.append(path)
            props.wait(10)
            return [("Name", path)]
        dock.load_thumbnail = load
        with patch("filevoyager.preview_dock.load_properties", properties):
            dock.set_item("first.png", True)
            self.wait_for(lambda: dock.job.sample[0] == "Loading preview")
            dock.set_item("second.png", True)
            self.wait_for(lambda: dock.job.active and dock.job.path == "second.png")
            first.set()
            self.wait_for(lambda: dock.job.sample[0] == "Reading properties" and seen)
            self.assertIsNone(dock.job.sample[2])
            dock.hide()
            self.assertFalse(dock.job.active)
            dock.set_item("last.png", True)
            props.set()
            self.wait_for(lambda: dock.future is None)
            QTest.qWait(100)
            self.assertEqual(dock.form.rowCount(), 0)
            self.assertEqual(seen, ["second.png"])
            dock.show()
            self.wait_for(lambda: dock.form.rowCount() == 1)
            self.assertEqual(seen, ["second.png", "last.png"])
            self.assertFalse(dock.job.active)
