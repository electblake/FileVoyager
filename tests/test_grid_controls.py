import os
import threading
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QItemSelectionModel, QSettings, QSignalBlocker, Qt

from PySide6.QtTest import QTest

from support import QtCase
from filevoyager.size_filter import LIMITS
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
        self.assertEqual(self.names(), ["tall.png"])
        self.assertEqual(w.selected_item_paths(), (self.folder / "tall.png",))
        self.assertTrue(w.orientation.isVisible())
        w.orientation.setCurrentIndex(0)
        self.assertEqual(self.names(), ["tall.png", "wide.png"])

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

    def test_three_modes_layout_hit_testing_and_restore(self):
        sizes = [(60, 90), (90, 60), (60, 60)] * 24
        for i, size in enumerate(sizes):
            Image.new("RGB", size).save(self.folder / f"{i:03}.png")
        other = self.folder / "other"
        other.mkdir()
        (self.folder / "notes.txt").touch()
        self.show_grid()
        w = self.window
        grid = w.grid
        self.select(2)
        chosen = w.selected_item_paths()
        self.assertEqual(grid.tile(0).height() - grid.caption, grid.width_px * 3 // 4)
        self.assertEqual(grid.tile(1).left() - grid.tile(0).right(), 7)
        self.assertEqual(grid.tile(grid.ncols).top() - grid.tile(0).bottom(), 7)
        w.view_actions["masonry"].trigger()
        self.wait_for(lambda: not w.pending_restore and w.model.orientation_future is None)
        grid.executeDelayedItemsLayout()
        heights = [0] * grid.ncols
        for row, name in enumerate(self.names()):
            tile = grid.tile(row)
            col = heights.index(min(heights))
            self.assertEqual(tile.left(), grid.left + col * (grid.width_px + 6))
            self.assertEqual(tile.top(), heights[col])
            if name.endswith(".png"):
                width, height = sizes[int(name[:3])]
                self.assertEqual(tile.height() - grid.caption, round(grid.width_px * height / width))
            heights[col] = tile.bottom() + 7
            index = w.model.index(row, 0, grid.rootIndex())
            grid.scrollTo(index)
            self.assertEqual(grid.indexAt(grid.visualRect(index).center()), index)
        self.assertEqual(w.selected_item_paths(), chosen)
        bar = grid.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.assertEqual(max(heights) - 6, bar.value() + grid.viewport().height())
        bar.setValue(bar.maximum() // 2)
        anchor = grid.visible_rows()[0]
        top = grid.tile(anchor).top() - bar.value()
        w.resize(w.width() + 160, w.height())
        grid.executeDelayedItemsLayout()
        self.assertEqual(grid.tile(anchor).top() - bar.value(), top)
        clicked = grid.indexAt(grid.visualRect(w.model.index(anchor + grid.ncols, 0, grid.rootIndex())).center())
        grid.scrollTo(clicked)
        point = grid.visualRect(clicked).center()
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(w.selection.currentIndex(), clicked)
        w.show_item_menu(grid, point)
        w.copy_path_action.trigger()
        self.assertEqual(w.file_clipboard.clipboard.text(), f'"{self.folder / clicked.data()}"')
        w.item_menus[grid].close()
        for target in (grid, "masonry"):
            anchor = grid.visible_rows()[0]
            offset = grid.tile(anchor).top() - bar.value()
            w.view_actions[target].trigger()
            self.assertEqual(grid.tile(anchor).top() - bar.value(), offset)
        w.navigate(str(other))
        self.wait_for(lambda: w.current_path == str(other) and not w.pending_restore)
        w.travel(-1)
        self.wait_for(lambda: w.current_path == str(self.folder) and not w.pending_restore)
        self.assertTrue(grid.masonry)
        self.assertTrue(w.view_actions["masonry"].isChecked())

    def test_file_size_boundaries_and_menu(self):
        # Supply exact byte counts in the in-memory records without allocating large files.
        from dataclasses import replace
        values = [0, *(n for _, low, _ in LIMITS[1:] for n in (low - 1, low)), 30_000_000_000]
        for number in values:
            (self.folder / f"{number}.txt").touch()
        self.show_grid()
        w = self.window
        for node in w.files.current.children:
            node.record = replace(node.record, size=int(node.record.name.split(".")[0]))
        button = w.size_filter
        self.assertEqual(button.text(), "All sizes")
        for i, (label, low, high) in enumerate(LIMITS):
            button.choose(i)
            self.assertEqual(button.text(), label)
            self.assertEqual(set(self.names()), {f"{n}.txt" for n in values if low <= n < high})
        button.menu().actions()[0].trigger()
        self.assertEqual(len(self.names()), len(values))
        button.menu().popup(button.mapToGlobal(button.rect().bottomLeft()))
        button.checks[0].click()
        button.checks[-1].click()
        self.assertTrue(button.menu().isVisible())
        self.assertEqual(button.text(), "2 size ranges")
        self.assertEqual(set(self.names()), {"0.txt", "99999.txt", "25000000000.txt", "30000000000.txt"})
        for check in button.checks[1:-1]:
            check.click()
        self.assertEqual(button.text(), "All sizes")
        self.assertEqual(len(self.names()), len(values))
        button.menu().actions()[1].trigger()
        self.assertEqual(set(self.names()), {"25000000000.txt", "30000000000.txt"})
        button.menu().close()

    def test_filters_sort_and_selection_shared_by_all_modes(self):
        for name, size, length in [("a", (60, 90), 900_000), ("b", (90, 60), 2_000_000),
                                   ("c", (60, 60), 10_000_000), ("d", (90, 60), 120_000)]:
            path = self.folder / f"{name}.png"
            Image.new("RGB", size).save(path)
            with path.open("ab") as stream:
                stream.truncate(length)
        self.show_grid()
        w = self.window
        w.sort_property.setCurrentText("Size")
        w.sort_direction.setCurrentText("Descending")
        self.wait_for(lambda: self.names() == ["c.png", "b.png", "a.png", "d.png"])
        w.orientation.setCurrentText("Landscape")
        self.wait_for(lambda: self.names() == ["c.png", "b.png", "d.png"])
        w.size_filter.checks[2].click()
        w.size_filter.checks[3].click()
        self.select(1)
        for view in (w.details, "masonry", w.grid, w.details):
            w.view_actions[view].trigger()
            self.wait_for(lambda: not w.pending_restore)
            self.assertEqual(self.names(), ["c.png", "b.png"])
            self.assertEqual(w.selected_item_paths(), (self.folder / "b.png",))
            self.assertEqual(w.sort_direction.currentText(), "Descending")
            self.assertEqual(w.details.horizontalHeader().sortIndicatorSection(), 1)
            self.assertTrue(w.orientation.isVisible())
            self.assertTrue(w.size_filter.isVisible())
        w.orientation.setCurrentIndex(0)
        self.assertEqual(self.names(), ["c.png", "b.png"])
        w.size_filter.clear()
        self.assertEqual(self.names(), ["c.png", "b.png", "a.png", "d.png"])

    def test_byte_sort_across_three_views(self):
        from dataclasses import replace
        sizes = {"a": 10_000_000, "b": 900_000, "c": 1_000_000_000, "d": 2_000_000}
        for name in sizes:
            (self.folder / name).touch()
        self.show_grid()
        w = self.window
        root = w.files.current
        for node in root.children:
            node.record = replace(node.record, size=sizes[node.record.name])
        root.records = tuple(node.record for node in root.children)
        self.select(0)
        w.sort_property.setCurrentText("Size")
        for direction, names in [("Ascending", ["b", "d", "a", "c"]), ("Descending", ["c", "a", "d", "b"])]:
            w.sort_direction.setCurrentText(direction)
            self.wait_for(lambda: self.names() == names)
            for view in (w.details, "masonry", w.grid):
                w.view_actions[view].trigger()
                self.wait_for(lambda: not w.pending_restore)
                self.assertEqual(self.names(), names)
                self.assertEqual(w.selected_item_paths(), (self.folder / "a",))
