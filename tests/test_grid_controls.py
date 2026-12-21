import os
import subprocess
import threading
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QItemSelectionModel, QSettings, QSignalBlocker, Qt

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolBar

from support import QtCase
from filevoyager.media_runtime import FFMPEG_BIN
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

    def test_length_sort_across_views(self):
        # The shorter video has more frames and a larger file size.
        for name, seconds, rate, size in [("a.mp4", 120, 1, "64x48"), ("z.MP4", 10, 30, "192x128")]:
            subprocess.run([FFMPEG_BIN / "ffmpeg.exe", "-v", "error", "-f", "lavfi", "-i",
                            f"testsrc2=size={size}:rate={rate}:duration={seconds}", "-c:v", "mpeg4",
                            self.folder / name], check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertGreater((self.folder / "z.MP4").stat().st_size, (self.folder / "a.mp4").stat().st_size)
        for name in ("b.png", "c.jpg"):
            Image.new("RGB", (60, 90)).save(self.folder / name)
        self.show_grid()
        w = self.window
        self.select(1)
        chosen = w.selected_item_paths()
        expected = ["b.png", "c.jpg", "z.MP4", "a.mp4"]
        w.sort_property.setCurrentText("Length")
        for direction, names in [("Ascending", expected), ("Descending", expected[::-1])]:
            w.sort_direction.setCurrentText(direction)
            self.wait_for(lambda: w.files.future is None and w.files.applying is None)
            for view in ("Details", "Masonry", "Grid"):
                w.view_mode.setCurrentText(view)
                self.wait_for(lambda: not w.pending_restore)
                self.assertEqual(self.names(), names)
                self.assertEqual(w.sort_property.currentText(), "Length")
                self.assertEqual(w.sort_direction.currentText(), direction)
                self.assertEqual(w.selected_item_paths(), chosen)
        w.details.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.wait_for(lambda: self.names() == sorted(expected))
        self.assertEqual(w.sort_property.currentText(), "Name")

    def test_length_refresh_and_reopen(self):
        Image.new("RGB", (60, 90)).save(self.folder / "still.png")
        (self.folder / "a.mov").touch()
        self.show_grid()
        w = self.window
        with patch("filevoyager.file_model.video_duration", side_effect=lambda record: record.size + 1):
            w.sort_property.setCurrentText("Length")
            w.sort_direction.setCurrentText("Descending")
            self.wait_for(lambda: w.files.future is None and w.files.applying is None)
            with QSignalBlocker(w.files.watcher):
                (self.folder / "b.mov").write_bytes(b"longer")
                w.files.request(w.files.current, True)
                self.wait_for(lambda: w.files.future is None and w.files.applying is None)
            self.assertEqual(self.names(), ["b.mov", "a.mov", "still.png"])
            filename = w.preferences.settings.fileName()
            w.close()
            prefs = FolderPreferences(QSettings(filename, QSettings.Format.IniFormat))
            self.window = ExplorerWindow(None, image_result, preferences=prefs)
            self.addCleanup(self.window.close)
            self.window.show()
            self.wait_for(lambda: self.window.current_path and not self.window.pending_restore
                          and self.window.files.future is None and self.window.files.applying is None)
            self.assertEqual(self.window.sort_property.currentText(), "Length")
            self.assertEqual(self.window.sort_direction.currentText(), "Descending")
            self.assertEqual(self.names(), ["b.mov", "a.mov", "still.png"])

    def test_length_sort_cancels_on_navigation(self):
        for i in range(5):
            (self.folder / f"{i}.mp4").touch()
        other = self.folder / "other"
        other.mkdir()
        (other / "note.txt").touch()
        self.show_grid()
        w = self.window
        started, release = threading.Event(), threading.Event()
        calls = []

        def duration(record):
            calls.append(threading.get_ident())
            started.set()
            release.wait(10)
            return 10

        self.addCleanup(release.set)
        with patch("filevoyager.file_model.video_duration", duration):
            w.sort_property.setCurrentText("Length")
            self.wait_for(started.is_set)
            self.assertNotEqual(calls[0], threading.get_ident())
            w.navigate(str(other))
            self.wait_for(lambda: w.current_path == str(other))
            release.set()
            self.wait_for(lambda: not w.pending_restore and w.files.future is None and w.files.applying is None)
            self.assertEqual(len(calls), 1)
            self.assertEqual(self.names(), ["note.txt"])
            self.assertEqual(w.sort_property.currentText(), "Length")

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

    def test_video_only_masonry_from_grid_and_cold_cache(self):
        for i in range(48):
            (self.folder / f"{i:02}.MP4").touch()

        def video_thumbnail(path, width, height):
            if int(os.path.basename(path)[:2]) % 2:
                return image_result(path, width, height // 2)
            return image_result(path, width // 2, height)

        settings = QSettings(str(self.folder.with_suffix(".ini")), QSettings.Format.IniFormat)
        w = ExplorerWindow(str(self.folder), video_thumbnail, preferences=FolderPreferences(settings))
        self.addCleanup(w.close)
        w.show()
        grid = w.grid
        self.wait_for(lambda: grid.count == 48 and w.thumbnails.completed >= 12)
        self.assertEqual(grid.tile(0).height(), grid.tile(1).height())
        for size in ("Medium", "Large"):
            w.icon_size.setCurrentText(size)
            w.view_mode.setCurrentText("Masonry")
            self.wait_for(lambda: grid.tiles and grid.tile(0).height() > grid.tile(1).height())
            for row, factor in [(0, 2), (1, 0.5)]:
                self.assertAlmostEqual(grid.tile(row).height() - grid.caption, grid.width_px * factor, delta=4)
            self.assertEqual(grid.tile(grid.ncols).left(), grid.tile(1).left())
            w.view_mode.setCurrentText("Grid")
            self.assertFalse(grid.tiles)
            self.assertEqual(grid.tile(0).height(), grid.tile(1).height())
            w.model.clear_dimensions()
            w.cache.entries.clear()
            w.cache.bytes_used = 0

    def test_masonry_populates_visible_videos_beyond_first_queue(self):
        for i in range(150):
            (self.folder / f"{i:03}.mp4").touch()
        self.show_grid()
        w = self.window
        w.resize(2300, 1450)
        w.view_mode.setCurrentText("Masonry")
        w.icon_size.setCurrentText("Small")
        grid = w.grid
        self.wait_for(lambda: len(grid.visible_rows()) > 128 and grid.tiles
                      and all(grid.tile(i).height() == grid.width_px + grid.caption for i in grid.visible_rows()), 15)
        self.assertLessEqual(w.thumbnails.peak_pending, 128)

    def test_masonry_reflows_before_scan_finishes(self):
        for i in range(40):
            Image.new("RGB", (30, 60) if i % 2 else (60, 30)).save(self.folder / f"{i:02}.png")
        self.show_grid()
        w = self.window
        release = threading.Event()
        original = Image.open
        opened = 0

        def read_header(path):
            nonlocal opened
            opened += 1
            if opened == 33:
                release.wait(10)
            return original(path)

        self.addCleanup(release.set)
        with patch("filevoyager.models.Image.open", read_header):
            w.view_mode.setCurrentText("Masonry")
            self.wait_for(lambda: w.grid.tiles and len({w.grid.tile(i).height() for i in range(40)}) > 1)
            self.assertFalse(w.model.dimensions_ready)
            release.set()
            self.wait_for(lambda: w.model.dimensions_ready)

    def test_masonry_starts_large_from_every_grid_size(self):
        for i, size in enumerate([(60, 120), (120, 60), (90, 90)] * 8):
            Image.new("RGB", size).save(self.folder / f"{i:02}.png")
        self.show_grid()
        w = self.window
        grid = w.grid
        self.select(2)
        chosen = w.selected_item_paths()
        for size in ("Small", "Medium", "Large"):
            w.view_mode.setCurrentText("Grid")
            w.icon_size.setCurrentText(size)
            grid.executeDelayedItemsLayout()
            self.assertEqual(len({grid.tile(i).height() for i in range(3)}), 1)
            w.view_mode.setCurrentText("Masonry")
            self.assertEqual(w.icon_size.currentText(), "Large")
            self.assertEqual(grid.iconSize().width(), 192)
            self.assertEqual(w.folder_state["size"], 192)
            self.wait_for(lambda: w.model.dimensions_ready and grid.tiles)
            grid.executeDelayedItemsLayout()
            automatic = [grid.tile(i) for i in range(24)]
            self.assertEqual(len({tile.height() for tile in automatic[:3]}), 3)
            w.icon_size.setCurrentText("Small")
            grid.executeDelayedItemsLayout()
            self.assertEqual(grid.iconSize().width(), 80)
            w.icon_size.setCurrentText("Large")
            grid.executeDelayedItemsLayout()
            self.assertEqual([grid.tile(i) for i in range(24)], automatic)
            self.assertEqual(w.selected_item_paths(), chosen)

    def test_display_controls_and_rotated_photos(self):
        for i, rotation in enumerate([1, 6, 8, 5, 7]):
            exif = Image.Exif()
            exif[274] = rotation
            Image.new("RGB", (90, 60)).save(self.folder / f"{i}.jpg", exif=exif)
        self.show_grid()
        w = self.window
        grid = w.grid
        top = w.findChild(QToolBar, "navigationToolbar")
        self.assertFalse(top.isAncestorOf(w.icon_size))
        self.assertFalse(top.isAncestorOf(w.view_mode))
        self.assertTrue(set(top.actions()).isdisjoint(w.view_actions.values()))
        self.assertIs(w.icon_size.parent(), w.view_mode.parent())
        self.assertEqual([w.view_mode.itemText(i) for i in range(3)], ["Details", "Grid", "Masonry"])
        self.select(1)
        chosen = w.selected_item_paths()
        w.view_mode.setCurrentText("Masonry")
        self.wait_for(lambda: grid.tiles and grid.tile(0).height() < grid.tile(1).height())
        for width, size in [(900, "Small"), (1800, "Large"), (1200, "Medium")]:
            w.resize(width, 780)
            w.icon_size.setCurrentText(size)
            self.wait_for(lambda: grid.ncols == round((grid.viewport().width() + 6) / (w.icon_size.currentData() + 6)))
            self.assertEqual(grid.tile(0).height() - grid.caption, round(grid.width_px * 2 / 3))
            for row in range(1, 5):
                self.assertEqual(grid.tile(row).height() - grid.caption, round(grid.width_px * 3 / 2))
        w.view_mode.setCurrentText("Grid")
        self.assertEqual(len({grid.tile(i).height() for i in range(5)}), 1)
        w.view_mode.setCurrentText("Details")
        self.wait_for(lambda: not w.pending_restore)
        self.assertFalse(w.icon_size.isEnabled())
        self.assertEqual(w.selected_item_paths(), chosen)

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
        self.assertEqual(w.view_mode.currentText(), "Masonry")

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
