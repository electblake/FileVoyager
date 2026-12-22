from concurrent.futures import ThreadPoolExecutor
from threading import Event

from PIL import Image
from PySide6.QtCore import QSortFilterProxyModel, QTimer, Qt, Signal
from PySide6.QtGui import QIcon

from filevoyager.activity import Job, current_job
from filevoyager.file_model import FileModel, IMAGE_SUFFIXES, VIDEO_SUFFIXES


MEDIA_SUFFIXES = IMAGE_SUFFIXES | VIDEO_SUFFIXES


def accepts(record, size_ranges, orientation, ratios):
    if size_ranges and (record.directory or not any(
            low <= record.size < high for low, high in size_ranges)):
        return False
    if not orientation:
        return True
    ratio = ratios.get(record)
    return ratio is not None and (ratio < 1) == (orientation == "Portrait")


def read_dimensions(records, cached, cancelled, publish):
    suffixes = tuple(IMAGE_SUFFIXES)
    job = current_job.get()
    ratios = {}
    missing = []
    for record in records:
        if cancelled.is_set():
            return
        if record.directory or not record.name.lower().endswith(suffixes):
            continue
        if record in cached:
            ratios[record] = cached[record]
        else:
            missing.append(record)
    total = len(ratios) + len(missing)
    job.report("Reading image dimensions", len(ratios), total)
    batch = {}
    # Start reflow while the worker continues reading the rest of the folder.
    batch_size = 16
    for record in missing:
        if cancelled.is_set():
            return
        with Image.open(record.path) as image:
            width, height = image.size
            # PNG getexif() decodes pixels. Read only metadata available in the header.
            if image.format != "PNG" or "exif" in image.info:
                if image.getexif().get(274) in (5, 6, 7, 8):
                    width, height = height, width
            ratios[record] = batch[record] = width / height
        if cancelled.is_set():
            return
        if len(batch) == batch_size:
            job.report("Reading image dimensions", len(ratios), total)
            publish(cancelled, batch)
            batch = {}
            batch_size *= 2
    job.report("Reading image dimensions", len(ratios), total)
    return ratios


class ThumbnailModel(QSortFilterProxyModel):
    """Paint only from memory. Thumbnail requests happen in the controller."""

    orientationChanged = Signal()
    dimensionsChanged = Signal()
    batchReady = Signal(object, object)

    def __init__(self, source, cache, parent=None):
        super().__init__(parent)
        self.cache = cache
        self.keys = {}
        self.ranks = None
        self.order_keys = {}
        source.rowsAboutToBeRemoved.connect(self.clear_order_keys)
        source.modelAboutToBeReset.connect(self.clear_order_keys)
        source.dataChanged.connect(self.clear_order_keys)
        self.size_ranges = ()
        self.face_filter = None
        self.detections = {}
        self.requested_orientation = ""
        self.orientation = ""
        self.ratios = {}
        self.video_ratios = {}
        self.dimensions_ready = False
        self.masonry = False
        self.batchReady.connect(self.publish_dimensions)
        self.dimension_job = Job("Image dimensions", 25)
        self.orientation_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="orientation")
        self.orientation_future = None
        self.orientation_timer = QTimer(self)
        self.orientation_timer.setInterval(16)
        self.orientation_timer.timeout.connect(self.finish_orientations)
        source.directoryScanned.connect(self.directory_scanned)
        self.setSourceModel(source)

    def set_masonry(self, enabled):
        self.masonry = enabled
        if enabled and not self.dimensions_ready:
            self.refresh_orientations()
        elif not enabled and not self.requested_orientation and self.orientation_future is not None:
            self.cancel_dimensions()

    def cancel_dimensions(self):
        self.cancel_orientation.set()
        self.dimension_job.finish("Superseded")

    def clear_dimensions(self):
        self.dimensions_ready = False
        if self.orientation_future is not None:
            self.cancel_dimensions()
        self.ratios = {}
        self.video_ratios.clear()

    def publish_dimensions(self, token, batch):
        if self.masonry and self.orientation_future is not None and token is self.cancel_orientation and not token.is_set():
            self.ratios.update(batch)
            self.dimensionsChanged.emit()

    def tile_ratios(self, root):
        if self.ranks is None and not self.orientation and not self.size_ranges and self.face_filter is None:
            nodes = self.mapToSource(root).internalPointer().children
        else:
            nodes = (self.mapToSource(self.index(row, 0, root)).internalPointer()
                     for row in range(self.rowCount(root)))
        # Video shapes come from the Shell thumbnails, independently of the still-image filter.
        ratios = self.ratios
        if self.video_ratios:
            ratios = ratios | self.video_ratios
        return (ratios.get(node.record) for node in nodes)

    def set_size_ranges(self, ranges):
        self.beginFilterChange()
        self.size_ranges = ranges
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        self.orientationChanged.emit()

    def set_orientation(self, orientation):
        self.requested_orientation = orientation
        if not orientation:
            if not self.masonry and self.orientation_future is not None:
                self.cancel_dimensions()
            self.apply_orientation()
        elif self.orientation or self.dimensions_ready:
            self.apply_orientation()
        else:
            self.refresh_orientations()

    def apply_orientation(self):
        self.beginFilterChange()
        self.orientation = self.requested_orientation
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        self.orientationChanged.emit()

    def directory_scanned(self, path):
        if path == self.sourceModel().current.path:
            if self.video_ratios:
                current = self.sourceModel().current.records
                self.video_ratios = {r: self.video_ratios[r] for r in current if r in self.video_ratios}
            self.dimensions_ready = False
            self.refresh_orientations()

    def refresh_orientations(self):
        root = self.sourceModel().current
        if not (self.requested_orientation or self.masonry) or not root.loaded:
            return
        if self.orientation_future is not None:
            if root.records is not self.orientation_records:
                self.cancel_dimensions()
            return
        self.orientation_records = root.records
        self.cancel_orientation = Event()
        self.dimension_job.begin("Checking image dimensions", root.path)
        self.orientation_future = self.dimension_job.submit(
            self.orientation_worker, read_dimensions, root.records, self.ratios.copy(), self.cancel_orientation, self.batchReady.emit)
        self.orientation_timer.start()

    def finish_orientations(self):
        if not self.orientation_future.done():
            return
        self.orientation_timer.stop()
        future = self.orientation_future
        self.orientation_future = None
        self.orientation_records = None
        result = future.result()
        if self.cancel_orientation.is_set():
            self.refresh_orientations()
        else:
            self.dimension_job.finish()
            self.dimensions_ready = True
            self.ratios = result
            if self.requested_orientation:
                self.apply_orientation()
            if self.masonry:
                self.dimensionsChanged.emit()

    def filterAcceptsRow(self, row, parent):
        if not parent.isValid() or not (self.orientation or self.size_ranges or self.face_filter is not None):
            return True
        record = parent.internalPointer().children[row].record
        return ((self.face_filter is None or self.detections.get(record) is self.face_filter)
                and accepts(record, self.size_ranges, self.orientation, self.ratios))

    def set_detection(self, face_filter, detections):
        if face_filter is None and self.face_filter is None:
            self.detections = detections
            return
        self.beginFilterChange()
        self.face_filter = face_filter
        self.detections = detections
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def close(self):
        self.orientation_timer.stop()
        if self.orientation_future is not None:
            self.cancel_dimensions()
            self.orientation_future.result()
        self.orientation_worker.shutdown()

    def clear_order_keys(self, *args):
        self.order_keys.clear()

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        self.ranks = None
        self.order_keys.clear()
        super().sort(-1)
        self.sourceModel().sort(column, order)

    def set_image_order(self, paths):
        self.ranks = {path: rank for rank, path in enumerate(paths)}
        self.order_keys.clear()
        self.invalidate()
        super().sort(0, Qt.SortOrder.AscendingOrder)

    def lessThan(self, left, right):
        return self.order_key(left) < self.order_key(right)

    def order_key(self, index):
        # Source indexes identify stable nodes across layout changes.
        # Clear before removal/reset and on metadata changes to avoid stale keys.
        identity = index.internalId()
        if identity not in self.order_keys:
            source = self.sourceModel()
            path = source.filePath(index)
            if source.navigation_path(index):
                key = (0, 0, path.casefold(), path)
            elif path in self.ranks:
                key = (1, self.ranks[path], "", "")
            else:
                key = (2, 0, path.casefold(), path)
            self.order_keys[identity] = key
        return self.order_keys[identity]

    def thumbnail_decoration(self, index):
        source_index = self.mapToSource(index)
        path = self.sourceModel().filePath(source_index)
        if (path.rpartition(".")[2].lower() in MEDIA_EXTENSIONS
                and not self.sourceModel().isDir(source_index)):
            icon = self.cache.get(self.keys.get(path))
            # Pending media stay undecorated; failures propagate from the service.
            return icon if icon is not None else QIcon()
        return self.data(index, Qt.ItemDataRole.DecorationRole)


MEDIA_EXTENSIONS = frozenset(suffix[1:] for suffix in MEDIA_SUFFIXES)
