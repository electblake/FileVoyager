from pathlib import Path
from threading import Event
from unittest.mock import patch
from _winapi import CreateJunction

from PySide6.QtCore import QItemSelectionModel, QPoint, QRect, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QToolBar

from support import QtCase
from test_browser import image_result
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


class FolderButtonTests(QtCase):
    def setUp(self):
        self.folder = self.root / self._testMethodName
        self.folder.mkdir()
        self.album = self.folder / "Album"
        self.album.mkdir()

    def open_window(self):
        settings = QSettings(str(self.folder.with_suffix(".ini")), QSettings.Format.IniFormat)
        w = self.w = ExplorerWindow(str(self.folder), image_result, preferences=FolderPreferences(settings))
        self.addCleanup(w.close)
        w.show()
        self.wait_for(lambda: w.current_path and not w.pending_restore)
        self.toolbar = w.findChild(QToolBar, "itemActionsToolbar")

    def select(self, *paths):
        self.w.selection.clearSelection()
        for path in paths:
            index = self.w.model.mapFromSource(self.w.files.index(str(path)))
            self.assertTrue(index.isValid())
            self.w.selection.select(index, QItemSelectionModel.SelectionFlag.Select
                                    | QItemSelectionModel.SelectionFlag.Rows)

    def click(self, action):
        button = self.toolbar.widgetForAction(action)
        self.assertTrue(button.isVisible() and button.isEnabled())
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

    def finished(self):
        self.wait_for(lambda: self.w.action_future is None)
        self.wait_for(lambda: not self.w.files.pending and self.w.files.future is None
                      and self.w.files.applying is None)

    def test_buttons_in_all_views_with_and_without_select(self):
        file = self.folder / "notes.txt"
        file.write_text("notes")
        self.open_window()
        w = self.w
        for mode in ("Details", "Grid", "Masonry"):
            w.view_mode.setCurrentText(mode)
            self.wait_for(lambda: not w.pending_restore)
            for width in (1500, 900, 760):
                w.resize(width, 720)
                for enabled in (True, False):
                    w.select_mode.setChecked(enabled)
                    QTest.qWait(30)
                    self.assertEqual(w.width(), width)
                    previous = -1
                    for action in (w.pack_action, w.flatten_action, w.unpack_action, w.join_action):
                        button = self.toolbar.widgetForAction(action)
                        self.assertTrue(button.isVisible())
                        self.assertTrue(self.toolbar.rect().contains(button.geometry()))
                        self.assertGreater(button.x(), previous)
                        previous = button.geometry().right()
                    self.assertLess(self.toolbar.geometry().right(), w.view_mode.x())
                    self.select(self.album)
                    self.assertTrue(w.flatten_action.isEnabled() and w.unpack_action.isEnabled())
                    self.select(self.album, file)
                    self.assertFalse(w.flatten_action.isEnabled() or w.unpack_action.isEnabled())
                    self.select(file)
                    self.assertTrue(w.pack_action.isEnabled())
            w.selection.clearSelection()
            view = w.views.currentWidget()
            index = w.model.mapFromSource(w.files.index(str(file)))
            QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=view.visualRect(index).center())
            self.assertEqual(w.selected_item_paths(), (file,))
            self.click(w.pack_action)
            self.assertTrue(w.pack_dialog.isVisible())
            w.pack_dialog.reject()
            w.selection.clearSelection()
            self.assertFalse(w.pack_action.isEnabled())

    def test_folder_buttons_stay_above_populated_grid_and_accept_edge_clicks(self):
        for number in range(80):
            (self.folder / f"photo-{number}.png").touch()
        self.open_window()
        w = self.w
        w.view_mode.setCurrentText("Grid")
        self.wait_for(lambda: not w.pending_restore and w.grid.verticalScrollBar().maximum() > 0)
        self.select(self.album)
        actions = (w.pack_action, w.flatten_action, w.unpack_action, w.join_action)
        buttons = [self.toolbar.widgetForAction(action) for action in actions]
        browser = w.views.parentWidget()
        viewport = w.grid.viewport()
        for width, checked in ((760, True), (1500, False), (900, True), (760, False)):
            w.resize(width, 680)
            w.select_mode.setChecked(checked)
            QTest.qWait(35)
            self.assertEqual(w.width(), width)
            for offset in (0, 75):
                w.grid.verticalScrollBar().setValue(offset)
                QTest.qWait(20)
                visible = QRect(viewport.mapTo(browser, QPoint()), viewport.size())
                self.assertLess(w.size_filter.geometry().bottom(), w.views.y())
                for button in buttons:
                    bounds = QRect(button.mapTo(browser, QPoint()), button.size())
                    self.assertFalse(button.autoRaise())
                    self.assertTrue(button.isVisible() and button.isEnabled())
                    self.assertTrue(browser.rect().contains(bounds))
                    self.assertLess(bounds.bottom(), w.views.y())
                    self.assertFalse(bounds.intersects(visible))
                    self.assertEqual(button.focusPolicy(), Qt.FocusPolicy.StrongFocus)
                    for point in (QPoint(3, 3), button.rect().bottomRight() - QPoint(3, 3)):
                        self.assertIs(browser.childAt(bounds.topLeft() + point), button)
        pack = buttons[0]
        QTest.mouseClick(pack, Qt.MouseButton.LeftButton, pos=QPoint(3, 3))
        self.assertTrue(w.pack_dialog.isVisible())
        w.pack_dialog.reject()

    def test_button_frames_and_interaction_states(self):
        self.open_window()
        self.select(self.album)
        w = self.w
        w.grid.setFocus()
        for action in (w.pack_action, w.flatten_action, w.unpack_action, w.join_action):
            button = self.toolbar.widgetForAction(action)
            QTest.mouseMove(self.toolbar, QPoint(0, 0))
            w.select_mode.setFocus()
            QTest.qWait(20)
            resting = button.grab().toImage()
            # Sample a blank vertical slice inside the left padding, away from text.
            edge = round(3 * resting.devicePixelRatio())
            self.assertGreater(len({resting.pixel(edge, y) for y in range(resting.height())}), 1)
            button.setFocus(Qt.FocusReason.TabFocusReason)
            self.assertTrue(button.hasFocus())
            focused = button.grab().toImage()
            w.select_mode.setFocus()
            QTest.mouseMove(button, button.rect().center())
            QTest.qWait(20)
            hovered = button.grab().toImage()
            QTest.mousePress(button, Qt.MouseButton.LeftButton, pos=QPoint(3, 3))
            self.assertTrue(button.isDown())
            pressed = button.grab().toImage()
            QTest.mouseRelease(button, Qt.MouseButton.LeftButton, pos=QPoint(-5, -5))
            w.selection.clearSelection()
            self.assertFalse(button.isEnabled())
            disabled = button.grab().toImage()
            states = [resting, focused, hovered, pressed, disabled]
            self.assertEqual(len({bytes(image.constBits()) for image in states}), 5, action.text())
            self.select(self.album)

    def test_unpack_moves_one_level_refreshes_and_removes_empty_sources(self):
        (self.album / "Day1/Camera").mkdir(parents=True)
        (self.album / "Day1/Camera/photo.txt").write_text("image")
        (self.album / "cover.txt").write_text("cover")
        empty = self.folder / "Empty"
        empty.mkdir()
        self.open_window()
        w = self.w
        w.view_mode.setCurrentText("Masonry")
        self.wait_for(lambda: not w.pending_restore)
        self.select(self.album, empty)
        self.click(w.unpack_action)
        self.finished()
        self.assertFalse(self.album.exists() or empty.exists())
        self.assertEqual((self.folder / "Day1/Camera/photo.txt").read_text(), "image")
        self.assertEqual((self.folder / "cover.txt").read_text(), "cover")
        self.assertEqual({w.model.index(i, 0, w.grid.rootIndex()).data()
                          for i in range(w.model.rowCount(w.grid.rootIndex()))}, {"Day1", "cover.txt"})
        self.assertEqual(w.action_job.name, "Unpack")
        self.assertEqual(w.action_job.sample[1:], (2, 2))

    def test_flatten_keeps_selected_folders_and_root_files_separate(self):
        other = self.folder / "Other"
        for folder in (self.album, other):
            (folder / "Day1/Camera").mkdir(parents=True)
            (folder / "Day1/Camera/photo.txt").write_text(folder.name)
            (folder / "cover.txt").write_text("cover")
        self.open_window()
        self.select(self.album, other)
        self.click(self.w.flatten_action)
        self.finished()
        for folder in (self.album, other):
            self.assertFalse((folder / "Day1").exists())
            self.assertEqual((folder / "photo.txt").read_text(), folder.name)
            self.assertEqual((folder / "cover.txt").read_text(), "cover")

    def test_unpack_folder_merge_skip_and_replace(self):
        for root, text in ((self.folder, "old"), (self.album, "new")):
            (root / "Day1").mkdir()
            (root / "Day1/photo.txt").write_text(text)
        (self.album / "Day1/unique.txt").write_text("unique")
        self.open_window()
        w = self.w
        answers = ["Skip All", "Replace All"]

        def answer(question):
            dialog = w.folder_merge.dialog
            if question.folder:
                dialog.button(QMessageBox.StandardButton.Yes).click()
            else:
                choice = answers.pop(0)
                next(b for b in dialog.buttons() if b.text() == choice).click()

        w.folder_merge.question.connect(answer)
        self.select(self.album)
        self.click(w.unpack_action)
        self.finished()
        self.assertEqual((self.folder / "Day1/photo.txt").read_text(), "old")
        self.assertEqual((self.album / "Day1/photo.txt").read_text(), "new")
        self.assertEqual((self.folder / "Day1/unique.txt").read_text(), "unique")
        self.assertEqual(w.action_job.skipped, 1)
        self.select(self.album)
        self.click(w.unpack_action)
        self.finished()
        self.assertFalse(self.album.exists())
        self.assertEqual((self.folder / "Day1/photo.txt").read_text(), "new")
        self.assertEqual(answers, [])

    def test_unpack_cancel_and_self_named_child_keep_source(self):
        (self.album / "Album").mkdir()
        (self.album / "Album/note").write_text("nested")
        self.open_window()
        self.select(self.album)
        self.click(self.w.unpack_action)
        self.finished()
        self.assertEqual(self.w.action_job.skipped, 1)
        self.assertEqual((self.album / "Album/note").read_text(), "nested")
        (self.folder / "file").write_text("old")
        (self.album / "file").write_text("new")
        w = self.w
        w.folder_merge.question.connect(lambda q: w.folder_merge.dialog.reject())
        self.select(self.album)
        self.click(w.unpack_action)
        self.finished()
        self.assertEqual(w.action_job.outcome, "Cancelled")
        self.assertEqual((self.folder / "file").read_text(), "old")
        self.assertEqual((self.album / "file").read_text(), "new")

    def test_unpack_stop_finishes_one_move_and_preserves_others(self):
        for i in range(32):
            (self.album / str(i)).write_text(str(i))
        self.open_window()
        w = self.w
        w.activity.show()
        self.select(self.album)
        entered, release = Event(), Event()
        self.addCleanup(release.set)
        rename = Path.rename

        def hold(source, target):
            entered.set()
            release.wait(10)
            return rename(source, target)

        with patch.object(Path, "rename", hold):
            self.click(w.unpack_action)
            self.wait_for(entered.is_set)
            row = w.activity.rows[w.action_job]
            self.wait_for(row.isVisible)
            self.assertFalse(w.unpack_action.isEnabled())
            row.stop.click()
            release.set()
            self.finished()
        self.assertEqual(w.action_job.outcome, "Stopped")
        self.assertEqual(len(list(self.album.iterdir())), 31)
        for i in range(32):
            files = [p / str(i) for p in (self.album, self.folder) if (p / str(i)).exists()]
            self.assertEqual(len(files), 1)
            self.assertEqual(files[0].read_text(), str(i))

    def test_junction_is_not_an_unpack_source(self):
        link = self.folder / "Link"
        CreateJunction(str(self.album), str(link))
        self.open_window()
        self.select(link)
        self.assertFalse(self.w.unpack_action.isEnabled())
        self.assertFalse(self.w.flatten_action.isEnabled())
