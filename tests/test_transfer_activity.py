from pathlib import Path
from threading import Event
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QPushButton

from support import QtCase
from test_browser import image_result
from filevoyager import item_actions
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


class TransferActivityTests(QtCase):
    def setUp(self):
        self.folder = self.root / self._testMethodName
        self.folder.mkdir()
        self.dest = self.folder / "target"
        self.dest.mkdir()
        settings = QSettings(str(self.folder.with_suffix(".ini")), QSettings.Format.IniFormat)
        w = self.w = ExplorerWindow(str(self.folder), image_result, preferences=FolderPreferences(settings))
        self.addCleanup(w.close)
        w.show()
        w.activity.show()
        self.wait_for(lambda: w.current_path and not w.pending_restore)
        self.clip = w.file_clipboard
        self.addCleanup(self.clip.clipboard.clear)

    def finished(self):
        w = self.w
        self.wait_for(lambda: w.action_future is None, 15)
        self.assertFalse(w.action_job.active)
        self.assertFalse(w.activity.rows[w.action_job].isVisible())
        w.activity.flush_logs()
        return w.action_job

    def test_nested_copy_and_move_conflict_decisions(self):
        w = self.w
        for choice, cut in (("Replace All", False), ("Skip All", True), ("Cancel", True)):
            source = self.folder / choice
            target = self.dest / choice
            for root, text in ((source, "new"), (target, "old")):
                (root / "nested").mkdir(parents=True)
                for relative in ("a.txt", "nested/b.txt", "nested/c.txt"):
                    (root / relative).write_text(text)
            answers = [QMessageBox.StandardButton.Yes, choice]
            samples = []

            def answer(question):
                w.activity.refresh()
                row = w.activity.rows[w.action_job]
                samples.append((row.label.toolTip(), row.stop.isEnabled(), row.bar.maximum()))
                dialog = w.folder_merge.dialog
                selected = answers.pop(0)
                if question.folder:
                    dialog.button(selected).click()
                elif selected == "Cancel":
                    dialog.button(QMessageBox.StandardButton.Cancel).click()
                else:
                    next(button for button in dialog.buttons() if button.text() == selected).click()

            w.folder_merge.question.connect(answer)
            self.clip.put((source,), cut)
            self.clip.paste(self.dest)
            job = self.finished()
            w.folder_merge.question.disconnect(answer)
            self.assertEqual(job.name, "Move" if cut else "Copy")
            self.assertEqual(len(samples), 2)
            for title, enabled, maximum in samples:
                self.assertIn("Waiting for conflict decision", title)
                self.assertFalse(enabled)
                self.assertEqual(maximum, 0)
            self.assertEqual(job.completed, 3 if choice == "Replace All" else 0)
            self.assertEqual(job.skipped, 3 if choice == "Skip All" else 0)
            self.assertEqual(job.sample[1:], (0 if choice == "Cancel" else 1, 1))
            self.assertEqual(job.outcome, "Cancelled" if choice == "Cancel" else "Completed")
            self.assertEqual((target / "nested/b.txt").read_text(), "old" if cut else "new")
            self.assertEqual((source / "nested/b.txt").read_text(), "new")
        self.assertIn("Move · Cancelled", w.activity.output.toPlainText())

    def test_stop_move_retains_remaining_clipboard_and_counts(self):
        paths = tuple(self.folder / f"{i}.txt" for i in range(8))
        for path in paths:
            path.write_text(path.name)
        self.clip.put(paths, True)
        original = Path.rename
        entered, release = Event(), Event()
        self.addCleanup(release.set)

        def rename(source, target):
            if source == paths[1]:
                entered.set()
                release.wait(10)
            return original(source, target)

        with patch.object(Path, "rename", rename):
            self.clip.paste(self.dest)
            self.wait_for(entered.is_set)
            w = self.w
            job = w.action_job
            w.activity.refresh()
            row = w.activity.rows[job]
            self.assertEqual([button.text() for button in row.findChildren(QPushButton)], ["Stop"])
            self.assertIn(str(paths[1]), row.label.toolTip())
            self.assertEqual((row.bar.value(), row.bar.maximum()), (1, 8))
            self.assertFalse(w.pack_action.isEnabled())
            row.stop.click()
            release.set()
            self.finished()
        self.assertEqual(job.sample[1:], (2, 8))
        self.assertEqual(job.completed, 2)
        self.assertIn("Move · Stopped · 2 completed", self.w.statusBar().currentMessage())
        self.assertEqual(self.clip.snapshot(), (paths[2:], True))
        self.assertEqual({path.name for path in self.dest.iterdir()}, {"0.txt", "1.txt"})
        self.assertIn("Move · Stopped", w.activity.output.toPlainText())

    def test_closing_pack_retires_destination_scan(self):
        w = self.w
        w.show_pack_dialog(paths=(self.dest,))
        dialog = w.pack_dialog
        entered, release = Event(), Event()
        self.addCleanup(release.set)
        scan = item_actions.pack_subfolders

        def discover(*args):
            entered.set()
            release.wait(10)
            return scan(*args)

        with patch.object(item_actions, "pack_subfolders", discover):
            QTest.keyClicks(dialog.folder_name, "archive")
            self.wait_for(entered.is_set)
            dialog.reject()
            self.assertFalse(dialog.scan_job.active)
            self.assertNotIn(dialog.scan_job, w.activity.rows)
            release.set()
            self.wait_for(lambda: not dialog.poll.isActive())
            self.assertEqual(dialog.names.rowCount(), 0)

    def test_pack_scan_and_nested_copy_stop(self):
        w = self.w
        source = self.folder / "photos"
        nested = source / "nested"
        nested.mkdir(parents=True)
        for i in range(12):
            (nested / str(i)).write_bytes(bytes([i]) * 1024)
        w.show_pack_dialog(paths=(source,))
        dialog = w.pack_dialog
        discovered, release = Event(), Event()
        self.addCleanup(release.set)
        scan = item_actions.pack_subfolders

        def discover(*args):
            discovered.set()
            release.wait(10)
            return scan(*args)

        with patch.object(item_actions, "pack_subfolders", discover):
            QTest.keyClicks(dialog.folder_name, "album")
            self.wait_for(discovered.is_set)
            self.wait_for(lambda: w.activity.rows[dialog.scan_job].isVisible())
            self.assertEqual(dialog.scan_job.sample, ("Scanning destinations", None, None))
            release.set()
            self.wait_for(lambda: not dialog.scan_job.active)
            self.assertNotIn(dialog.scan_job, w.activity.rows)
        dialog.copy_mode.setChecked(True)
        write = item_actions.shutil.copyfileobj
        entered = Event()
        release.clear()

        def copy(incoming, outgoing):
            entered.set()
            release.wait(10)
            write(incoming, outgoing)

        with patch.object(item_actions.shutil, "copyfileobj", copy):
            dialog.accept()
            self.wait_for(entered.is_set)
            job = w.action_job
            self.assertEqual(job.name, "Pack to Folder")
            self.assertEqual(Path(job.path).parent, nested)
            w.activity.rows[job].stop.click()
            release.set()
            self.finished()
        self.assertEqual(job.outcome, "Stopped")
        self.assertEqual(job.completed, 1)
        self.assertEqual(job.sample[1:], (0, 1))
        copied, = (self.folder / "album/photos/nested").iterdir()
        self.assertEqual(copied.read_bytes(), (nested / copied.name).read_bytes())
        self.assertEqual(len(list(nested.iterdir())), 12)

    def test_join_many_nested_files_then_stop_flatten(self):
        w = self.w
        folders = tuple(self.folder / f"source{i}" for i in range(8))
        for i, folder in enumerate(folders):
            (folder / "nested/deep").mkdir(parents=True)
            for j in range(64):
                (folder / "nested/deep" / f"{i}-{j}").write_text("payload")
        w.show_join_dialog(paths=folders)
        dialog = w.join_dialog
        dialog.folder_name.setText("joined")
        dialog.copy_mode.setChecked(True)
        dialog.accept()
        job = self.finished()
        self.assertEqual(job.name, "Join to Folder")
        self.assertEqual(job.sample[1:], (8, 8))
        self.assertEqual(job.completed, 512)
        joined = self.folder / "joined"
        self.assertEqual(len(list((joined / "nested/deep").iterdir())), 512)
        entered, release = Event(), Event()
        self.addCleanup(release.set)
        original = Path.rename

        def rename(source, target):
            entered.set()
            release.wait(10)
            return original(source, target)

        with patch.object(Path, "rename", rename):
            w.tree_action_path = joined
            w.tree_flatten_action.trigger()
            self.wait_for(entered.is_set)
            self.assertNotIn(job, w.activity.rows)
            self.assertEqual(w.action_job.name, "Flatten")
            self.assertIn("Moving", w.action_job.path)
            w.activity.rows[w.action_job].stop.click()
            release.set()
            job = self.finished()
        self.assertEqual(job.outcome, "Stopped")
        self.assertEqual(job.completed, 1)
        self.assertEqual(len(list((joined / "nested/deep").iterdir())), 511)
        self.assertEqual(sum(path.is_file() for path in joined.iterdir()), 1)

    def test_rename_merge_partial_cancel(self):
        source = self.folder / "before"
        source.mkdir()
        for name in ("a", "b", "c"):
            (source / name).write_text("new")
            (self.dest / name).write_text("old")
        w = self.w
        answers = ["Replace", "Skip", "Cancel"]

        def answer(question):
            dialog = w.folder_merge.dialog
            if question.folder:
                dialog.button(QMessageBox.StandardButton.Yes).click()
            else:
                choice = answers.pop(0)
                next(b for b in dialog.buttons() if b.text().replace("&", "") == choice).click()

        w.folder_merge.question.connect(answer)
        w.merge_renamed_folder(source, self.dest)
        job = self.finished()
        self.assertEqual(job.name, "Folder merge")
        self.assertEqual((job.completed, job.skipped), (1, 1))
        self.assertEqual(len(list(source.iterdir())), 2)
        self.assertEqual(sum(p.read_text() == "new" for p in self.dest.iterdir()), 1)
        self.assertIn("Folder merge · Cancelled", w.activity.output.toPlainText())
        self.assertIn("1 completed · 1 skipped", w.activity.output.toPlainText())
