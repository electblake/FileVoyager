from concurrent.futures import ThreadPoolExecutor
from threading import Event

from PIL import Image
from PySide6.QtCore import QSortFilterProxyModel, QTimer, Qt, Signal
from PySide6.QtGui import QIcon

from filevoyager.file_model import FileModel


IMAGE_SUFFIXES = frozenset({
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff",
    ".gif", ".avif", ".heic", ".heif", ".jxl",
})

MEDIA_SUFFIXES = IMAGE_SUFFIXES | frozenset({
    ".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi", ".wmv",
    ".mpg", ".mpeg", ".ts", ".mts", ".m2ts",
})


def read_orientations(records, cached, cancelled):
    suffixes = tuple(IMAGE_SUFFIXES)
    orientations = {}
    for record in records:
        if cancelled.is_set():
            return
        if record.directory or not record.name.lower().endswith(suffixes):
            continue
        if record in cached:
            orientations[record] = cached[record]
        else:
            with Image.open(record.path) as image:
                orientations[record] = "Portrait" if image.width / image.height < 1 else "Landscape"
    return orientations


class ThumbnailModel(QSortFilterProxyModel):
    """Paint only from memory. Thumbnail requests happen in the controller."""

    orientationChanged = Signal()

    def __init__(self, source, cache, parent=None):
        super().__init__(parent)
        self.cache = cache
        self.keys = {}
        self.ranks = None
        self.order_keys = {}
        source.rowsAboutToBeRemoved.connect(self.clear_order_keys)
        source.modelAboutToBeReset.connect(self.clear_order_keys)
        source.dataChanged.connect(self.clear_order_keys)
        self.requested_orientation = ""
        self.orientation = ""
        self.orientations = {}
        self.orientation_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="orientation")
        self.orientation_future = None
        self.orientation_timer = QTimer(self)
        self.orientation_timer.setInterval(16)
        self.orientation_timer.timeout.connect(self.finish_orientations)
        source.directoryScanned.connect(self.refresh_orientations)
        self.setSourceModel(source)

    def set_orientation(self, orientation):
        self.requested_orientation = orientation
        if not orientation:
            if self.orientation_future is not None:
                self.cancel_orientation.set()
            self.apply_orientation({})
        elif self.orientation:
            self.apply_orientation(self.orientations)
        else:
            self.refresh_orientations(self.sourceModel().current.path)

    def apply_orientation(self, orientations):
        self.beginFilterChange()
        self.orientations = orientations
        self.orientation = self.requested_orientation
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        self.orientationChanged.emit()

    def refresh_orientations(self, path):
        root = self.sourceModel().current
        if not self.requested_orientation or path != root.path or not root.loaded:
            return
        if self.orientation_future is not None:
            if root.records is not self.orientation_records:
                self.cancel_orientation.set()
            return
        self.orientation_records = root.records
        self.cancel_orientation = Event()
        self.orientation_future = self.orientation_worker.submit(
            read_orientations, root.records, self.orientations, self.cancel_orientation)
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
            self.refresh_orientations(self.sourceModel().current.path)
        elif result != self.orientations or self.orientation != self.requested_orientation:
            self.apply_orientation(result)

    def filterAcceptsRow(self, row, parent):
        if not self.orientation or not parent.isValid():
            return True
        record = parent.internalPointer().children[row].record
        return self.orientations.get(record) == self.orientation

    def close(self):
        self.orientation_timer.stop()
        if self.orientation_future is not None:
            self.cancel_orientation.set()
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
