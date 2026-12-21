import os
import threading
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QItemSelectionModel, QSettings, QSignalBlocker, Qt

from support import QtCase
from test_browser import image_result
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


class GridControlTests(QtCase):
    def setUp(self):
        self.folder = self.root / self._testMethodName
        self.folder.mkdir()

    def show_grid(self):
        settings = QSettings(str(self.folder.with_suffix(".ini")), QSettings.Format.IniFormat)
        self.window = ExplorerWindow(str(self.folder), image_result, preferences=FolderPreferences(settings))
        self.addCleanup(self.window.close)
        self.window.show()
        self.wait_for(lambda: self.window.current_path and not self.window.pending_restore)
        self.window.switch_view(self.window.grid)
        self.wait_for(lambda: not self.window.pending_restore)

    def names(self):
        root = self.window.grid.rootIndex()
        model = self.window.model
        return [model.index(row, 0, root).data() for row in range(model.rowCount(root))]

    def select(self, row):
        index = self.window.model.index(row, 0, self.window.grid.rootIndex())
        self.window.selection.select(index, QItemSelectionModel.SelectionFlag.Select
                                     | QItemSelectionModel.SelectionFlag.Rows)

    def test_sort_properties_and_shared_selection(self):
        for name, size, stamp in [("a.txt", 10, 3), ("b.csv", 2, 2), ("c.log", 100, 1)]:
            path = self.folder / name
            path.write_bytes(bytes(size))
            os.utime(path, (1700000000, 1700000000 + stamp))
        self.show_grid()
        w = self.window
        self.select(0)
        self.select(2)
        for column, expected in [("Size", ["b.csv", "a.txt", "c.log"]),
                                 ("Type", ["b.csv", "c.log", "a.txt"]),
                                 ("Date modified", ["c.log", "b.csv", "a.txt"]),
                                 ("Name", ["a.txt", "b.csv", "c.log"])]:
            w.sort_property.setCurrentText(column)
            for direction, names in [("Ascending", expected), ("Descending", expected[::-1])]:
                w.sort_direction.setCurrentText(direction)
                self.wait_for(lambda: w.files.future is None and w.files.applying is None)
                self.assertEqual(self.names(), names)
                self.assertEqual(set(w.selected_item_paths()), {self.folder / "a.txt", self.folder / "c.log"})
        w.details.sortByColumn(1, Qt.SortOrder.AscendingOrder)
        self.assertEqual(w.sort_property.currentText(), "Size")
        self.assertEqual(w.sort_direction.currentText(), "Ascending")

    def test_return_from_similarity_to_name_sort(self):
        for name in ("a.txt", "b.txt"):
            (self.folder / name).touch()
        self.show_grid()
        w = self.window
        paths = [(self.folder / name).as_posix() for name in self.names()]
        w.apply_image_order(SimpleNamespace(paths=paths, order=[1, 0]))
        self.assertEqual(self.names(), ["b.txt", "a.txt"])
        self.assertFalse(w.sort_direction.isEnabled())
        w.sort_property.setCurrentText("Name")
        self.assertEqual(self.names(), ["a.txt", "b.txt"])
        self.assertTrue(w.sort_direction.isEnabled())

    def test_sort_during_directory_refresh_keeps_new_files(self):
        (self.folder / "one.txt").touch()
        self.show_grid()
        w = self.window
        with QSignalBlocker(w.files.watcher):
            (self.folder / "two.txt").touch()
            w.files.request(w.files.current, True)
            w.sort_direction.setCurrentText("Descending")
            self.wait_for(lambda: w.files.future is None and w.files.applying is None)
        self.assertEqual(self.names(), ["two.txt", "one.txt"])

    def test_orientation_and_sort(self):
        for name, size in [("a.png", (600, 900)), ("b.PNG", (900, 600)), ("c.png", (600, 600))]:
            Image.new("RGB", size).save(self.folder / name)
        (self.folder / "dir.png").mkdir()
        (self.folder / "notes.txt").touch()
        (self.folder / "movie.mp4").touch()
        self.show_grid()
        w = self.window
        self.assertEqual(w.orientation.currentText(), "Any Orientation")
        for control in (w.sort_property, w.sort_direction, w.orientation):
            self.assertTrue(control.isVisible(), control.currentText())
        self.assertEqual(len(self.names()), 6)
        self.select(self.names().index("a.png"))
        threads = []
        original = Image.open

        def read_header(path):
            threads.append(threading.get_ident())
            return original(path)

        with patch("filevoyager.models.Image.open", read_header):
            w.orientation.setCurrentText("Portrait")
            self.wait_for(lambda: self.names() == ["a.png"])
            self.assertEqual(w.selected_item_paths(), (self.folder / "a.png",))
            w.orientation.setCurrentText("Landscape")
            self.wait_for(lambda: self.names() == ["b.PNG", "c.png"])
            self.select(0)
            w.sort_direction.setCurrentText("Descending")
            self.wait_for(lambda: self.names() == ["c.png", "b.PNG"])
            self.assertEqual(w.selected_item_paths(), (self.folder / "b.PNG",))
            w.select_all_action.trigger()
            self.assertEqual(len(w.selected_item_paths()), 2)
            self.assertIn("2 selected", w.status.text())
            w.orientation.setCurrentIndex(0)
            self.assertEqual(len(self.names()), 6)
            self.assertEqual(set(w.selected_item_paths()), {self.folder / "b.PNG", self.folder / "c.png"})
        self.assertEqual(len(threads), 3)
        self.assertNotIn(threading.get_ident(), threads)

    def test_filtered_folder_changes_and_view_switch(self):
        Image.new("RGB", (5, 3)).save(self.folder / "wide.png")
        self.show_grid()
        w = self.window
        w.orientation.setCurrentText("Portrait")
        self.wait_for(lambda: not self.names())
        self.assertFalse(w.select_all_action.isEnabled())
        Image.new("RGB", (3, 5)).save(self.folder / "tall.png")
        self.wait_for(lambda: self.names() == ["tall.png"])
        self.select(0)
        w.switch_view(w.details)
        self.assertEqual(self.names(), ["tall.png", "wide.png"])
        self.assertEqual(w.selected_item_paths(), (self.folder / "tall.png",))
        self.assertFalse(w.orientation.isVisible())

    def test_navigate_during_filter(self):
        Image.new("RGB", (3, 5)).save(self.folder / "small.png")
        other = self.folder / "other"
        other.mkdir()
        (other / "text.txt").touch()
        self.show_grid()
        w = self.window
        started, release = threading.Event(), threading.Event()
        original = Image.open

        def read_header(path):
            started.set()
            release.wait(5)
            return original(path)

        with patch("filevoyager.models.Image.open", read_header):
            w.orientation.setCurrentText("Portrait")
            self.wait_for(started.is_set)
            w.navigate(str(other))
            self.wait_for(lambda: w.current_path == str(other) and not w.pending_restore)
            release.set()
            self.wait_for(lambda: w.model.orientation_future is None)
        self.assertEqual(w.orientation.currentIndex(), 0)
        self.assertEqual(self.names(), ["text.txt"])
