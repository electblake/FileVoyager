from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QItemSelectionModel, QPersistentModelIndex, QSettings, QSignalBlocker, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialogButtonBox, QInputDialog, QLineEdit, QMessageBox, QToolBar

from support import QtCase
from test_browser import image_result
from filevoyager.item_actions import flatten_folders, join_to_folder, pack_to_folder, transfer_item, transfer_items
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow
from filevoyager.file_model import directory_snapshot
from filevoyager.directory_tree import path_key


class ItemOperationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_skip_all_in_transfer_keeps_folder_confirmations_and_unique_files(self):
        destination = self.root / "target"
        destination.mkdir()
        paths = (self.root / "first", self.root / "second")
        for source in paths:
            source.mkdir()
            target = destination / source.name
            target.mkdir()
            (source / "same.txt").write_text("new")
            (target / "same.txt").write_text("old")
            (source / "unique.txt").write_text("unique")
        ask = Mock(side_effect=["merge", "skip_all", "merge"])
        transfer_items(paths, destination, False, ask)
        self.assertEqual([call.args[2] for call in ask.call_args_list], [True, False, True])
        for source in paths:
            self.assertEqual((source / "same.txt").read_text(), "new")
            self.assertEqual((destination / source.name / "same.txt").read_text(), "old")
            self.assertEqual((destination / source.name / "unique.txt").read_text(), "unique")
            self.assertFalse((source / "unique.txt").exists())

    def test_replace_all_across_pack_and_join_copy_inputs(self):
        for operation in (pack_to_folder, join_to_folder):
            with self.subTest(operation=operation):
                target = self.root / operation.__name__
                target.mkdir()
                inputs = []
                for name in ("a", "b"):
                    folder = self.root / (operation.__name__ + name)
                    folder.mkdir()
                    source = folder / name
                    source.write_text("new")
                    (target / name).write_text("old")
                    inputs.append(folder if operation is join_to_folder else source)
                ask = Mock(side_effect=["merge", "replace_all"])
                operation(inputs, target, True, ask)
                self.assertEqual([call.args[2] for call in ask.call_args_list], [True, False])
                for name in ("a", "b"):
                    self.assertEqual((target / name).read_text(), "new")
                    self.assertEqual((self.root / (operation.__name__ + name) / name).read_text(), "new")

    def test_move_failure_does_not_copy_over_a_new_conflict(self):
        source, target = self.root / "source.txt", self.root / "target.txt"
        source.write_text("source")

        def raced_rename(path, destination):
            destination.write_text("created during move")
            raise FileExistsError(destination)

        with patch.object(Path, "rename", raced_rename):
            with self.assertRaises(FileExistsError):
                transfer_item(source, target, False, Mock())
        self.assertEqual(source.read_text(), "source")
        self.assertEqual(target.read_text(), "created during move")

    def test_cross_volume_move_copies_before_removing_source(self):
        for directory in (False, True):
            source, target = self.root / f"source-{directory}", self.root / f"target-{directory}"
            if directory:
                source.mkdir()
                (source / "child.txt").write_text("contents")
            else:
                source.write_text("contents")
            original_stat = Path.stat
            measured = []

            def volume_stat(path, *args, **kwargs):
                result = original_stat(path, *args, **kwargs)
                if path == source and not measured:
                    measured.append(True)
                    return SimpleNamespace(st_dev=result.st_dev + 1)
                return result

            with patch.object(Path, "stat", volume_stat):
                transfer_item(source, target, False, Mock())
            self.assertFalse(source.exists())
            self.assertEqual((target / "child.txt" if directory else target).read_text(), "contents")

    def test_pack_move_and_copy_files_and_folders(self):
        for copy_mode in (True, False):
            with self.subTest(copy_mode=copy_mode):
                source = self.root / str(copy_mode)
                source.mkdir()
                (source / "file.txt").write_text("file")
                (source / "folder" / "nested").mkdir(parents=True)
                (source / "folder" / "nested" / "child.txt").write_text("child")
                (source / "untouched.txt").write_text("untouched")
                paths = (source / "file.txt", source / "folder")
                target = source / "packed"
                pack_to_folder(paths, target, copy_mode, Mock())
                self.assertEqual((target / "file.txt").read_text(), "file")
                self.assertEqual((target / "folder/nested/child.txt").read_text(), "child")
                self.assertEqual([path.exists() for path in paths], [copy_mode, copy_mode])
                self.assertEqual((source / "untouched.txt").read_text(), "untouched")

    def test_flatten_multiple_selected_folders_leaves_root_and_others_alone(self):
        folders = [self.root / name for name in ("one", "two", "unselected")]
        for folder in folders:
            (folder / "nested/deeper").mkdir(parents=True)
            (folder / "empty").mkdir()
            (folder / "top.txt").write_text("top")
            (folder / "nested/deeper/child.txt").write_text(folder.name)
        flatten_folders(folders[:2])
        for folder in folders[:2]:
            self.assertEqual({path.name for path in folder.iterdir()}, {"top.txt", "child.txt"})
            self.assertEqual((folder / "child.txt").read_text(), folder.name)
        self.assertTrue((folders[2] / "nested/deeper/child.txt").is_file())
        self.assertEqual(set(self.root.iterdir()), set(folders))

    def test_join_moves_or_copies_contents_without_nesting_selected_folders(self):
        for copy_mode in (False, True):
            source = self.root / str(copy_mode)
            first, second = source / "one", source / "two"
            (first / "nested").mkdir(parents=True)
            second.mkdir()
            (first / "a.txt").write_text("a")
            (first / "nested/child.txt").write_text("child")
            (second / "b.txt").write_text("b")
            (source / "unselected.txt").write_text("untouched")
            destination = source / "Joined"
            join_to_folder((first, second), destination, copy_mode, Mock())
            self.assertEqual({item.name for item in destination.iterdir()}, {"a.txt", "b.txt", "nested"})
            self.assertEqual((destination / "nested/child.txt").read_text(), "child")
            self.assertEqual((destination / "a.txt").read_text(), "a")
            self.assertEqual((destination / "b.txt").read_text(), "b")
            self.assertTrue(first.is_dir() and second.is_dir())
            self.assertEqual(bool(list(first.iterdir())), copy_mode)
            self.assertEqual(bool(list(second.iterdir())), copy_mode)
            self.assertEqual((source / "unselected.txt").read_text(), "untouched")

    def test_pack_and_join_share_file_conflict_choices_in_move_and_copy_modes(self):
        for operation in (pack_to_folder, join_to_folder):
            for copy_mode in (False, True):
                for answer in ("replace", "skip", "cancel"):
                    with self.subTest(operation=operation.__name__, copy=copy_mode, answer=answer):
                        root = self.root / f"{operation.__name__}-{copy_mode}-{answer}"
                        source, destination = root / "source", root / "target"
                        source.mkdir(parents=True)
                        destination.mkdir()
                        item = source / "same.txt"
                        item.write_text("new")
                        (destination / item.name).write_text("old")
                        ask = Mock(side_effect=["merge", answer])
                        paths = (item,) if operation is pack_to_folder else (source,)
                        result = operation(paths, destination, copy_mode, ask)
                        self.assertEqual(ask.call_count, 2)
                        self.assertEqual(ask.call_args.args, (item, destination / item.name, False))
                        self.assertEqual((destination / item.name).read_text(),
                                         "new" if answer == "replace" else "old")
                        self.assertEqual(item.exists(), copy_mode or answer != "replace")
                        if answer == "cancel":
                            self.assertIn("stopped", result)

    def test_pack_and_join_declining_existing_destination_changes_nothing(self):
        for operation in (pack_to_folder, join_to_folder):
            root = self.root / operation.__name__
            source, destination = root / "source", root / "target"
            source.mkdir(parents=True)
            destination.mkdir()
            item = source / "item.txt"
            item.write_text("source")
            paths = (item,) if operation is pack_to_folder else (source,)
            ask = Mock(return_value="cancel")
            self.assertEqual(operation(paths, destination, False, ask), "Action cancelled")
            self.assertTrue(item.exists())
            self.assertEqual(list(destination.iterdir()), [])
            ask.assert_called_once_with(paths[0], destination, True)

    def test_join_duplicate_nested_folders_merge_and_keep_source_in_copy_mode(self):
        for copy_mode in (False, True):
            root = self.root / str(copy_mode)
            first, second, destination = root / "one", root / "two", root / "Joined"
            for source in (first, second):
                (source / "nested").mkdir(parents=True)
                (source / "nested/same.txt").write_text(source.name)
            (second / "nested/unique.txt").write_text("unique")
            ask = Mock(return_value="skip")
            join_to_folder((first, second), destination, copy_mode, ask)
            ask.assert_called_once_with(second / "nested/same.txt", destination / "nested/same.txt", False)
            self.assertEqual((destination / "nested/same.txt").read_text(), "one")
            self.assertEqual((second / "nested/same.txt").read_text(), "two")
            self.assertEqual((destination / "nested/unique.txt").read_text(), "unique")
            self.assertEqual((second / "nested/unique.txt").exists(), copy_mode)

    def test_collisions_surface_without_overwriting(self):
        nested = self.root / "nested"
        nested.mkdir()
        (self.root / "same.txt").write_text("original")
        (nested / "same.txt").write_text("nested")
        with self.assertRaises(FileExistsError):
            flatten_folders((self.root,))
        self.assertEqual((self.root / "same.txt").read_text(), "original")
        self.assertEqual((nested / "same.txt").read_text(), "nested")


class ItemActionUiTests(QtCase):
    def test_pack_type_ahead(self):
        folder = self.root / "type-ahead"
        folder.mkdir()
        (folder / "Photo Archive" / "Nested").mkdir(parents=True)
        source = folder / "photo.txt"
        source.write_text("contents")
        settings = QSettings(str(self.root / "type-ahead.ini"), QSettings.Format.IniFormat)
        settings.setValue("actions/pack_folder_name", "Photo Prints")
        window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(settings))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
        window.show_pack_dialog(paths=(source,))
        dialog = window.pack_dialog
        field = dialog.folder_name
        self.wait_for(field.hasFocus)
        self.assertEqual(field.selectedText(), "Photo Prints")
        self.assertIsNone(self.app.activePopupWidget())
        QTest.keyClicks(field, "hot")
        popup = dialog.completer.popup()
        self.wait_for(lambda: dialog.names.rowCount() == 2)
        self.assertTrue(popup.isVisible())
        self.assertEqual(dialog.completer.completionCount(), 2)
        QTest.keyClicks(popup, "o a")
        self.assertEqual(dialog.completer.completionCount(), 1)
        QTest.keyClick(popup, Qt.Key.Key_Down)
        QTest.keyClick(popup, Qt.Key.Key_Return)
        self.assertEqual(field.text(), "Photo Archive")
        self.assertTrue(dialog.isVisible())
        QTest.keyClicks(field, "s")
        self.assertEqual(field.text(), "Photo Archives")
        self.assertFalse(popup.isVisible())
        field.selectAll()
        QTest.keyClicks(field, "p")
        QTest.keyClick(field, Qt.Key.Key_Backspace)
        self.assertFalse(popup.isVisible())
        QTest.keyClicks(field, "Photo")
        QTest.keyClick(popup, Qt.Key.Key_Return)
        self.assertFalse(dialog.isVisible())
        self.wait_for(lambda: (folder / "Photo/photo.txt").exists())
        self.assertEqual(settings.value("actions/pack_folder_name", type=list), ["Photo", "Photo Prints"])
        self.wait_for(lambda: window.action_future is None)

        other = self.root / "other-parent"
        other.mkdir()
        item = other / "second.txt"
        item.touch()
        window.show_pack_dialog(paths=(item,))
        dialog = window.pack_dialog
        QTest.keyClicks(dialog.folder_name, "prints")
        popup = dialog.completer.popup()
        QTest.keyClick(popup, Qt.Key.Key_Down)
        QTest.keyClick(popup, Qt.Key.Key_Return)
        self.assertEqual(dialog.folder_name.text(), "Photo Prints")
        QTest.keyClick(dialog.folder_name, Qt.Key.Key_Return)
        self.wait_for(lambda: window.action_future is None)
        self.assertTrue((other / "Photo Prints/second.txt").exists())
        self.assertEqual(settings.value("actions/pack_folder_name", type=list), ["Photo Prints", "Photo"])

    def test_pack_settings(self):
        folder = self.root / "pack-settings"
        folder.mkdir()
        (folder / "A").mkdir()
        (folder / "B").mkdir()
        settings = QSettings(str(self.root / "pack-settings.ini"), QSettings.Format.IniFormat)
        settings.setValue("actions/pack_folder_name", ["One", "Two"])
        window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(settings))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
        window.menuBar().actions()[0].menu().actions()[0].trigger()
        limits = self.app.activeModalWidget()
        self.assertEqual((limits.recent.value(), limits.subfolders.value()), (100, 100))
        limits.recent.setValue(1)
        limits.subfolders.setValue(0)
        limits.accept()
        window.show_pack_dialog(paths=(folder / "A",))
        QTest.keyClicks(window.pack_dialog.folder_name, "o")
        self.assertEqual(window.pack_dialog.names.stringList(), ["One"])
        window.pack_dialog.reject()
        window.show_pack_settings()
        limits = self.app.activeModalWidget()
        self.assertEqual((limits.recent.value(), limits.subfolders.value()), (1, 0))
        limits.recent.setValue(0)
        limits.subfolders.setValue(1)
        limits.accept()
        window.show_pack_dialog(paths=(folder / "A",))
        dialog = window.pack_dialog
        self.assertEqual(dialog.folder_name.text(), "")
        QTest.keyClicks(dialog.folder_name, "a")
        self.wait_for(lambda: dialog.names.rowCount() == 1)
        self.assertIn(dialog.names.stringList()[0], ("A", "B"))
        dialog.reject()

    def test_pack_waits_for_inflight_preview_without_blocking_ui_and_restores_copy_preview(self):
        folder = self.root / "pack-inflight-preview"
        folder.mkdir()
        source = folder / "file.txt"
        source.write_text("contents")
        window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(
            QSettings(str(self.root / "pack-inflight-preview.ini"), QSettings.Format.IniFormat)))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
        self.wait_for(lambda: window.model.rowCount(window.details.rootIndex()) == 1)
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        dock = window.preview_dock
        load = dock.load

        def delayed_load(request):
            started.set()
            release.wait(5)
            return load(request)

        with patch.object(dock, "load", side_effect=delayed_load):
            index = window.model.mapFromSource(window.files.index(str(source)))
            window.selection.setCurrentIndex(index, QItemSelectionModel.SelectionFlag.ClearAndSelect
                                             | QItemSelectionModel.SelectionFlag.Rows)
            self.wait_for(started.is_set)
            window.show_pack_dialog()
            window.pack_dialog.folder_name.setText("Copied")
            window.pack_dialog.copy_mode.setChecked(True)
            window.pack_dialog.accept()
            QTest.qWait(120)
            premature_copy = (folder / "Copied" / source.name).exists()
            release.set()
            self.wait_for(lambda: window.action_future is None)
            self.wait_for(lambda: dock.path == str(source).replace("\\", "/")
                          and dock.form.rowCount() > 0)
        self.assertFalse(premature_copy)
        self.assertEqual((folder / "Copied" / source.name).read_text(), "contents")

    def test_pack_keeps_video_preview_released_during_selection_updates(self):
        folder = self.root / "pack-video-selection"
        folder.mkdir()
        video = (Path(__file__).parent / "fixtures" / "preview-video.mp4").read_bytes()
        paths = tuple(folder / f"{number}.mp4" for number in range(3))
        for path in paths:
            path.write_bytes(video)
        window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(
            QSettings(str(self.root / "pack-video-selection.ini"), QSettings.Format.IniFormat)))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
        self.wait_for(lambda: window.model.rowCount(window.details.rootIndex()) == 3)
        for path in paths:
            index = window.model.mapFromSource(window.files.index(str(path)))
            window.selection.setCurrentIndex(index, QItemSelectionModel.SelectionFlag.Select
                                             | QItemSelectionModel.SelectionFlag.Rows)
        dock = window.preview_dock
        self.wait_for(lambda: dock.play_button.isEnabled() and dock.future is None)
        moved = threading.Event()
        proceed = threading.Event()

        def transfer(source, *args):
            result = transfer_item(source, *args)
            if source == paths[0]:
                moved.set()
                proceed.wait(5)
            return result

        with patch("filevoyager.item_actions.transfer_item", side_effect=transfer):
            window.show_pack_dialog()
            window.pack_dialog.folder_name.setText("Packed")
            window.pack_dialog.accept()
            self.wait_for(moved.is_set)
            self.wait_for(lambda: len(window.selected_item_paths()) == 2)
            QTest.qWait(120)
            preview_path = dock.path
            preview_pending = dock.pending
            preview_source = dock.player.source()
            proceed.set()
            self.wait_for(lambda: window.action_future is None)
        self.assertEqual(preview_path, "")
        self.assertIsNone(preview_pending)
        self.assertTrue(preview_source.isEmpty())
        self.assertEqual({path.name for path in (folder / "Packed").iterdir()},
                         {path.name for path in paths})
        self.assertTrue(all(not path.exists() for path in paths))

    def test_pack_remembers_only_explicit_folder_answers_until_help_reset(self):
        root = self.root / "remember-pack"
        target = root / "target"
        target.mkdir(parents=True)
        source = root / "same.txt"
        source.write_text("new")
        existing = target / source.name
        existing.write_text("old")

        def open_window():
            settings = QSettings(str(root / "options.ini"), QSettings.Format.IniFormat)
            window = ExplorerWindow(str(root), image_result, preferences=FolderPreferences(settings))
            window.show()
            self.addCleanup(window.close)
            self.wait_for(lambda: window.current_path == str(root) and not window.pending_restore)
            return window

        def pack():
            window.show_pack_dialog(paths=(source,))
            window.pack_dialog.folder_name.setText("target")
            window.pack_dialog.accept()
            self.wait_for(lambda: window.action_future is None or isinstance(self.app.activeModalWidget(), QMessageBox))
            return self.app.activeModalWidget()

        def confirm():
            dialog = pack()
            self.assertEqual(dialog.windowTitle(), "Confirm Folder Replace")
            self.assertEqual(dialog.checkBox().text(), "Remember my decision")
            self.assertFalse(dialog.checkBox().isChecked())
            return dialog

        def reset():
            settings = window.preferences.settings
            settings.setValue("actions/pack_recent_limit", 17)
            help_menu = next(a.menu() for a in window.menuBar().actions() if a.text() == "&Help")
            next(a for a in help_menu.actions() if a.text() == "Reset remembered options").trigger()
            self.assertEqual(settings.value("actions/pack_recent_limit", type=int), 17)

        window = open_window()
        buttons = QMessageBox.StandardButton
        confirm().button(buttons.No).click()
        self.wait_for(lambda: window.action_future is None)
        for dismiss in (lambda d: d.close(), lambda d: QTest.keyClick(d, Qt.Key.Key_Escape)):
            dialog = confirm()
            dialog.checkBox().setChecked(True)
            dismiss(dialog)
            self.wait_for(lambda: window.action_future is None)

        dialog = confirm()
        dialog.checkBox().setChecked(True)
        dialog.button(buttons.No).click()
        self.wait_for(lambda: window.action_future is None)
        window.close()
        window = open_window()
        self.assertIsNone(pack())
        reset()
        dialog = confirm()
        dialog.checkBox().setChecked(True)
        dialog.button(buttons.Yes).click()
        for attempt in range(2):
            if attempt:
                window.close()
                window = open_window()
                pack()
            self.wait_for(lambda: isinstance(self.app.activeModalWidget(), QMessageBox))
            conflict = self.app.activeModalWidget()
            self.assertEqual(conflict.windowTitle(), "Replace or Skip File")
            self.assertIsNone(conflict.checkBox())
            conflict.defaultButton().click()
            self.wait_for(lambda: window.action_future is None)
            self.assertEqual(existing.read_text(), "old")
            self.assertEqual(source.read_text(), "new")
        reset()
        confirm().button(buttons.No).click()
        self.wait_for(lambda: window.action_future is None)

    def test_pack_and_join_use_rename_dialogs_from_worker_in_move_and_copy_modes(self):
        for action in ("pack", "join"):
            for copy_mode in (False, True):
                with self.subTest(action=action, copy_mode=copy_mode):
                    root = self.root / f"conflict-{action}-{copy_mode}"
                    source, destination = root / "source", root / "target"
                    source.mkdir(parents=True)
                    destination.mkdir()
                    (source / "same.txt").write_text("new")
                    (destination / "same.txt").write_text("old")
                    window = ExplorerWindow(str(root), image_result, preferences=FolderPreferences(
                        QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)))
                    window.show()
                    self.addCleanup(window.close)
                    self.wait_for(lambda: window.current_path == str(root) and not window.pending_restore)
                    questions = []
                    ui_thread = threading.get_ident()

                    def answer(question):
                        self.assertEqual(threading.get_ident(), ui_thread)
                        questions.append(question.folder)
                        dialog = window.folder_merge.dialog
                        if question.folder:
                            self.assertEqual(dialog.windowTitle(), "Confirm Folder Replace")
                            dialog.button(QMessageBox.StandardButton.Yes).click()
                        else:
                            self.assertEqual(dialog.windowTitle(), "Replace or Skip File")
                            next(button for button in dialog.buttons() if button.text() == "&Replace").click()

                    window.folder_merge.question.connect(answer)
                    paths = (source / "same.txt",) if action == "pack" else (source,)
                    getattr(window, f"show_{action}_dialog")(paths=paths)
                    dialog = getattr(window, f"{action}_dialog")
                    # Pack's destination is relative to the selected item's parent.
                    if action == "pack":
                        destination.rename(source / "target")
                        destination = source / "target"
                    dialog.folder_name.setText("target")
                    dialog.copy_mode.setChecked(copy_mode)
                    dialog.accept()
                    self.wait_for(lambda: window.action_future is None)
                    self.assertEqual(questions, [True, False])
                    self.assertEqual((destination / "same.txt").read_text(), "new")
                    self.assertEqual((source / "same.txt").exists(), copy_mode)
                    window.close()

    def test_pack_refreshes_loaded_views_once_without_watcher_notifications(self):
        folder = self.root / "refresh-pack"
        folder.mkdir()
        for number in range(1200):
            (folder / f"{number:04}.txt").touch()
        window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(
            QSettings(str(self.root / "refresh-pack.ini"), QSettings.Format.IniFormat)))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
        self.wait_for(lambda: window.model.rowCount(window.details.rootIndex()) == 1200)
        self.wait_for(lambda: path_key(folder) in window.folders.nodes)
        tree_root = window.folders.index_for_path(str(folder))
        window.tree.expand(tree_root)
        self.wait_for(lambda: window.folders.nodes[path_key(folder)].loaded
                      and window.folders.active_key is None)
        survivor = QPersistentModelIndex(window.files.index(str(folder / "1199.txt")))
        resets, scans = [], []
        window.files.modelReset.connect(lambda: resets.append(True))

        def scan(*args):
            scans.append((args[0], threading.get_ident()))
            return directory_snapshot(*args)

        paths = tuple(folder / f"{number:04}.txt" for number in range(1000))
        with QSignalBlocker(window.files.watcher), QSignalBlocker(window.folders.watcher), patch(
                "filevoyager.file_model.directory_snapshot", side_effect=scan):
            window.show_pack_dialog(paths=paths)
            window.pack_dialog.folder_name.setText("Packed")
            window.pack_dialog.accept()
            self.wait_for(lambda: window.action_future is None)
            self.wait_for(lambda: window.model.rowCount(window.details.rootIndex()) == 201)
            self.wait_for(lambda: path_key(folder / "Packed") in window.folders.nodes)
            self.wait_for(lambda: window.files.future is None and window.files.applying is None
                          and not window.files.pending)
        self.assertEqual([path_key(path) for path, _ in scans], [path_key(folder)])
        self.assertTrue(all(thread != threading.get_ident() for _, thread in scans))
        self.assertFalse(resets)
        self.assertTrue(survivor.isValid())
        self.assertEqual(survivor.data(), "1199.txt")
        self.assertLessEqual(window.files.peak_batch, 512)
        window.switch_view(window.grid)
        self.wait_for(lambda: not window.pending_restore)
        self.assertEqual(window.model.rowCount(window.grid.rootIndex()), 201)

    def test_join_refreshes_cached_source_after_navigation_without_notifications(self):
        folder = self.root / "refresh-join"
        source = folder / "source"
        source.mkdir(parents=True)
        (source / "file.txt").write_text("content")
        other = self.root / "refresh-unrelated"
        other.mkdir()
        window = ExplorerWindow(str(source), image_result, preferences=FolderPreferences(
            QSettings(str(self.root / "refresh-join.ini"), QSettings.Format.IniFormat)))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(source) and not window.pending_restore)
        self.wait_for(lambda: window.files.rowCount(window.files.index(str(source))) == 1)
        window.navigate(str(other))
        self.wait_for(lambda: window.current_path == str(other) and not window.pending_restore)
        self.wait_for(lambda: window.files.future is None and window.files.applying is None)
        scans = []

        def scan(*args):
            scans.append(path_key(args[0]))
            return directory_snapshot(*args)

        with QSignalBlocker(window.files.watcher), QSignalBlocker(window.folders.watcher), patch(
                "filevoyager.file_model.directory_snapshot", side_effect=scan):
            window.show_join_dialog(paths=(source,))
            window.join_dialog.folder_name.setText("Joined")
            window.join_dialog.accept()
            self.wait_for(lambda: window.action_future is None)
            self.wait_for(lambda: window.files.rowCount(window.files.index(str(source))) == 0)
            self.wait_for(lambda: window.files.future is None and window.files.applying is None)
        self.assertEqual(scans, [path_key(source)])
        self.assertEqual(window.current_path, str(other))
        self.assertEqual((folder / "Joined/file.txt").read_text(), "content")

    def test_join_selected_folders_from_toolbar_and_menu(self):
        for view_name in ("details", "grid"):
            for trigger in ("toolbar", "menu"):
                with self.subTest(view=view_name, trigger=trigger):
                    folder = self.root / f"join-{view_name}-{trigger}"
                    for name in ("one", "two", "unselected"):
                        (folder / name).mkdir(parents=True)
                        (folder / name / f"{name}.txt").write_text(name)
                    window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(
                        QSettings(str(self.root / f"{folder.name}.ini"), QSettings.Format.IniFormat)))
                    window.show()
                    self.addCleanup(window.close)
                    self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
                    self.wait_for(lambda: window.model.rowCount(window.details.rootIndex()) == 3)
                    self.assertFalse(window.join_action.isEnabled())
                    view = getattr(window, view_name)
                    window.switch_view(view)
                    self.wait_for(lambda: not window.pending_restore)
                    for name in ("one", "two"):
                        index = window.model.mapFromSource(window.files.index(str(folder / name)))
                        window.selection.select(index, QItemSelectionModel.SelectionFlag.Select
                                                 | QItemSelectionModel.SelectionFlag.Rows)
                    self.assertTrue(window.join_action.isEnabled())
                    if trigger == "toolbar":
                        toolbar = window.findChild(QToolBar, "itemActionsToolbar")
                        QTest.mouseClick(toolbar.widgetForAction(window.join_action), Qt.MouseButton.LeftButton)
                    else:
                        point = view.visualRect(index).center()
                        QTest.mouseClick(view.viewport(), Qt.MouseButton.RightButton, pos=point)
                        self.app.sendEvent(view.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                                           point, view.viewport().mapToGlobal(point)))
                        menu = window.item_menus[view]
                        QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                                         pos=menu.actionGeometry(window.join_action).center())
                    dialog = window.join_dialog
                    self.assertTrue(dialog.isVisible())
                    self.assertEqual(dialog.windowTitle(), "Join to Folder")
                    dialog.folder_name.setText("Joined")
                    QTest.mouseClick(dialog.buttons.button(QDialogButtonBox.StandardButton.Ok),
                                     Qt.MouseButton.LeftButton)
                    self.assertFalse(window.join_action.isEnabled())
                    self.wait_for(lambda: window.action_future is None)
                    self.assertEqual({item.name for item in (folder / "Joined").iterdir()},
                                     {"one.txt", "two.txt"})
                    self.assertEqual((folder / "unselected/unselected.txt").read_text(), "unselected")
                    window.close()

    def test_pack_moves_mouse_selected_files_from_toolbar_and_context_menu(self):
        for view_name in ("details", "grid"):
            for trigger in ("toolbar", "menu", "menu-outside-selection"):
                with self.subTest(view=view_name, trigger=trigger):
                    folder = self.root / f"pack-{view_name}-{trigger}"
                    folder.mkdir()
                    for number in range(5):
                        (folder / f"{number}.txt").write_text(str(number))
                    window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(
                        QSettings(str(self.root / f"{folder.name}.ini"), QSettings.Format.IniFormat)))
                    window.show()
                    self.addCleanup(window.close)
                    self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
                    self.wait_for(lambda: window.model.rowCount(window.details.rootIndex()) == 5)
                    window.preview_dock.hide()
                    window.similarity_dock.hide()
                    view = getattr(window, view_name)
                    window.switch_view(view)
                    self.wait_for(lambda: not window.pending_restore)
                    window.activateWindow()
                    for row, modifiers in ((0, Qt.KeyboardModifier.NoModifier),
                                           (2, Qt.KeyboardModifier.ShiftModifier),
                                           (4, Qt.KeyboardModifier.ControlModifier)):
                        index = window.model.index(row, 0, view.rootIndex())
                        view.scrollTo(index)
                        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                                         modifiers, view.visualRect(index).center())
                    expected = {folder / f"{row}.txt" for row in (0, 1, 2, 4)}
                    self.assertEqual(set(window.selected_item_paths()), expected)
                    if trigger == "toolbar":
                        toolbar = window.findChild(QToolBar, "itemActionsToolbar")
                        QTest.mouseClick(toolbar.widgetForAction(window.pack_action), Qt.MouseButton.LeftButton)
                    else:
                        row = 3 if trigger == "menu-outside-selection" else 1
                        point = view.visualRect(window.model.index(row, 0, view.rootIndex())).center()
                        QTest.mouseClick(view.viewport(), Qt.MouseButton.RightButton, pos=point)
                        self.app.sendEvent(view.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                                           point, view.viewport().mapToGlobal(point)))
                        menu = window.item_menus[view]
                        QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                                         pos=menu.actionGeometry(window.pack_action).center())
                    dialog = window.pack_dialog
                    self.assertTrue(dialog.isVisible())
                    dialog.folder_name.setText("Packed")
                    QTest.mouseClick(dialog.buttons.button(QDialogButtonBox.StandardButton.Ok),
                                     Qt.MouseButton.LeftButton)
                    self.wait_for(lambda: window.action_future is None)
                    self.assertEqual({path.name for path in (folder / "Packed").iterdir()},
                                     {path.name for path in expected})
                    self.assertTrue(all(not path.exists() for path in expected))
                    self.assertTrue((folder / "3.txt").exists())
                    window.close()

    def test_item_context_menus_preserve_selection_and_reuse_actions(self):
        folder = self.root / "context-items"
        folder.mkdir()
        for name in ("one.txt", "two.txt", "three.txt"):
            (folder / name).write_text(name)
        window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(
            QSettings(str(self.root / "context.ini"), QSettings.Format.IniFormat)))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
        self.wait_for(lambda: window.model.rowCount(window.details.rootIndex()) == 3)
        window.activateWindow()
        for view in (window.details, window.grid):
            window.switch_view(view)
            self.wait_for(lambda: not window.pending_restore)
            window.selection.clearSelection()
            indexes = [window.model.index(row, 0, view.rootIndex()) for row in range(3)]
            for index in indexes[:2]:
                window.selection.select(index, QItemSelectionModel.SelectionFlag.Select
                                         | QItemSelectionModel.SelectionFlag.Rows)
            point = view.visualRect(indexes[0]).center()
            QTest.mouseClick(view.viewport(), Qt.MouseButton.RightButton, pos=point)
            self.app.sendEvent(view.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                               point, view.viewport().mapToGlobal(point)))
            menu = window.item_menus[view]
            self.assertTrue(menu.isVisible())
            expected = list(window.file_clipboard.actions[view][:2])
            if view is window.grid:
                expected.append(window.copy_path_action)
            expected.extend([window.file_clipboard.context_actions[view], window.rename_actions[view]])
            if view is window.grid:
                expected.append(window.grid_explorer_action)
            self.assertEqual(menu.actions()[:len(expected)], expected)
            self.assertTrue(menu.actions()[len(expected)].isSeparator())
            self.assertEqual(menu.actions()[len(expected) + 1:], [window.flatten_action, window.pack_action,
                                                                 window.join_action])
            self.assertEqual(len(window.selection.selectedRows()), 2)
            self.assertFalse(window.flatten_action.isEnabled())
            self.assertFalse(window.rename_actions[view].isEnabled())
            menu.close()
            point = view.visualRect(indexes[2]).center()
            QTest.mouseClick(view.viewport(), Qt.MouseButton.RightButton, pos=point)
            self.app.sendEvent(view.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                               point, view.viewport().mapToGlobal(point)))
            self.assertEqual(window.selection.selectedRows(), indexes[:2])
            self.assertFalse(window.rename_actions[view].isEnabled())
            menu.close()
            QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
            QTest.mouseClick(view.viewport(), Qt.MouseButton.RightButton, pos=point)
            self.app.sendEvent(view.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse,
                               point, view.viewport().mapToGlobal(point)))
            self.assertEqual(window.selection.selectedRows(), [indexes[2]])
            self.assertTrue(window.rename_actions[view].isEnabled())
            QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                             pos=menu.actionGeometry(window.rename_actions[view]).center())
            editor = view.findChild(QLineEdit)
            self.assertTrue(editor.isVisible())
            QTest.keyClick(editor, Qt.Key.Key_Escape)
            self.wait_for(lambda: view.findChild(QLineEdit) is None)
            view.customContextMenuRequested.emit(view.viewport().rect().bottomRight())
            self.assertFalse(menu.isVisible())
            self.assertTrue(window.background_menus[view].isVisible())
            window.background_menus[view].close()

    def test_tree_context_menu_targets_clicked_folder(self):
        folder = self.root / "tree-context"
        source = folder / "one"
        (source / "nested").mkdir(parents=True)
        (source / "nested" / "file.txt").write_text("contents")
        window = ExplorerWindow(str(folder), image_result, preferences=FolderPreferences(
            QSettings(str(self.root / "tree-context.ini"), QSettings.Format.IniFormat)))
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and not window.pending_restore)
        self.wait_for(lambda: window.folders.file_path(window.tree.currentIndex()) == str(folder))
        parent = window.tree.currentIndex()
        window.tree.expand(parent)
        self.wait_for(lambda: window.folders.rowCount(parent) == 1
                      and window.folders.file_path(window.folders.index(0, 0, parent)) == str(source))
        index = window.folders.index(0, 0, parent)
        window.tree.scrollTo(index)
        point = window.tree.visualRect(index).center()
        window.tree.customContextMenuRequested.emit(point)
        self.assertTrue(window.tree_item_menu.isVisible())
        self.assertEqual(window.tree_action_path, source)
        window.tree_item_menu.close()
        window.tree_flatten_action.trigger()
        self.wait_for(lambda: window.action_future is None)
        self.assertEqual((source / "file.txt").read_text(), "contents")
        self.assertFalse((source / "nested").exists())
        window.tree_pack_action.trigger()
        window.pack_dialog.folder_name.setText("Packed")
        window.pack_dialog.copy_mode.setChecked(True)
        window.pack_dialog.accept()
        self.wait_for(lambda: window.action_future is None)
        self.assertEqual((folder / "Packed" / "one" / "file.txt").read_text(), "contents")
        window.tree_rename_action.trigger()
        dialog = window.findChild(QInputDialog)
        self.assertTrue(dialog.isVisible())
        dialog.setTextValue("renamed")
        dialog.accept()
        self.wait_for(lambda: (folder / "renamed").exists())
        self.assertFalse(source.exists())

    def test_selection_dialog_worker_and_navigation(self):
        folder = self.root / "items"
        folder.mkdir()
        (folder / "one").mkdir()
        (folder / "two").mkdir()
        (folder / "file.txt").write_text("text")
        preferences = FolderPreferences(QSettings(str(self.root / "actions.ini"), QSettings.Format.IniFormat))
        window = ExplorerWindow(str(folder), image_result, preferences=preferences)
        window.show()
        self.addCleanup(window.close)
        self.wait_for(lambda: window.current_path == str(folder) and
                      window.model.rowCount(window.details.rootIndex()) == 3)
        self.assertFalse(window.pack_action.isEnabled())
        self.assertFalse(window.flatten_action.isEnabled())
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        for name in ("one", "two"):
            index = window.model.mapFromSource(window.files.index(str(folder / name)))
            window.selection.select(index, flags)
        self.assertTrue(window.flatten_action.isEnabled())
        window.switch_view(window.grid)
        self.assertEqual(set(window.selected_item_paths()), {folder / "one", folder / "two"})
        index = window.model.mapFromSource(window.files.index(str(folder / "file.txt")))
        window.selection.select(index, flags)
        self.assertFalse(window.flatten_action.isEnabled())
        window.pack_action.trigger()
        dialog = window.pack_dialog
        self.assertTrue(dialog.isVisible())
        self.assertFalse(dialog.copy_mode.isChecked())
        self.assertFalse(dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled())
        dialog.reject()
        self.assertIsNone(window.action_future)
        window.pack_action.trigger()
        dialog = window.pack_dialog
        dialog.folder_name.setText("Packed")
        dialog.copy_mode.setChecked(True)
        self.assertTrue(dialog.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled())
        started, release = threading.Event(), threading.Event()
        threads = []

        def pack(*args):
            threads.append(threading.get_ident())
            started.set()
            release.wait(5)
            pack_to_folder(*args)

        with patch("filevoyager.window.pack_to_folder", side_effect=pack):
            dialog.accept()
            self.wait_for(started.is_set)
            self.assertEqual(window.statusBar().currentMessage(), "Packing selected items…")
            self.assertFalse(window.pack_action.isEnabled())
            self.assertFalse(window.flatten_action.isEnabled())
            window.navigate(str(self.root))
            self.wait_for(lambda: window.current_path == str(self.root))
            release.set()
            self.wait_for(lambda: window.action_future is None)
        self.assertNotEqual(threads, [threading.get_ident()])
        self.assertEqual((folder / "Packed/file.txt").read_text(), "text")
        self.assertTrue((folder / "file.txt").exists())
        self.assertEqual(window.statusBar().currentMessage(), "Action complete")
