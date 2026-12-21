import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from support import QtCase
from test_browser import image_result
from filevoyager.activity import logger
from filevoyager.directory_tree import DirectoryTreeModel, scan_directories
from filevoyager.file_model import directory_snapshot
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


class ActivityTests(QtCase):
    def setUp(self):
        self.folder = self.root / self._testMethodName
        self.folder.mkdir()
        self.other = self.folder / "other"
        self.other.mkdir()
        self.settings = str(self.folder.with_suffix(".ini"))
        self.w = self.open_window()

    def open_window(self):
        prefs = FolderPreferences(QSettings(self.settings, QSettings.Format.IniFormat))
        w = ExplorerWindow(str(self.folder), image_result, preferences=prefs)
        self.addCleanup(w.close)
        w.show()
        self.wait_for(lambda: w.current_path and not w.pending_restore and not w.folders.job.active, 15)
        return w

    def test_visibility_restart_and_status(self):
        w = self.w
        for visible in (True, False):
            a = w.activity
            action = a.toggleViewAction()
            self.assertIn(action, w.menuBar().actions()[2].menu().actions())
            if visible:
                action.trigger()
                self.assertTrue(a.isVisible())
                a.close()
                self.assertFalse(action.isChecked())
                action.trigger()
            else:
                a.close()
            w.close()
            w = self.open_window()
            self.assertEqual(w.activity.isVisible(), visible)
            self.assertEqual(w.activity.toggleViewAction().isChecked(), visible)
            self.assertEqual(w.dockWidgetArea(w.activity), Qt.DockWidgetArea.BottomDockWidgetArea)
            for mode in ("Details", "Grid", "Masonry"):
                w.view_mode.setCurrentText(mode)
                self.wait_for(lambda: not w.pending_restore)
                self.assertTrue(w.statusBar().isVisible())

    def test_worker_logs_follow_copy_clear_and_bounds(self):
        a = self.w.activity
        a.show()
        a.clear_logs()
        def write_logs():
            for n in range(2100):
                logger.info("Original worker message %d", n)
        with ThreadPoolExecutor(1) as pool:
            pool.submit(write_logs).result()
        a.refresh()
        self.wait_for(lambda: a.output.verticalScrollBar().maximum() > 0)
        self.assertEqual(a.output.blockCount(), 2000)
        scroll = a.output.verticalScrollBar()
        self.assertEqual(scroll.value(), scroll.maximum())
        a.follow.click()
        scroll.setValue(50)
        first = a.output.firstVisibleBlock().text()
        logging.getLogger("another.module").warning("An unrelated record")
        a.refresh()
        self.assertEqual(a.output.firstVisibleBlock().text(), first)
        a.follow.click()
        self.assertEqual(scroll.value(), scroll.maximum())
        a.copy.click()
        text = QApplication.clipboard().text()
        self.assertEqual(text, a.output.toPlainText())
        self.assertIn("Original worker message 2099", text)
        self.assertRegex(text, r"\d\d:\d\d:\d\d WARNING An unrelated record")
        a.clear.click()
        self.assertFalse(a.output.toPlainText())
        logger.info("After clear")
        a.refresh()
        self.assertIn("After clear", a.output.toPlainText())

    def test_two_live_tree_queues_and_controls(self):
        w = self.w
        a = w.activity
        a.show()
        first = w.folders
        second = DirectoryTreeModel(QIcon())
        second.job.name = "Second tree"
        self.addCleanup(second.close)
        a.watch(second.job)
        second.reveal_path(str(self.other))
        self.wait_for(lambda: not second.job.active, 15)
        release = threading.Event()
        self.addCleanup(release.set)
        def slow(path):
            release.wait(10)
            return scan_directories(path)
        with patch("filevoyager.directory_tree.scan_directories", slow):
            for tree in (first, second):
                tree.request_scan(str(self.folder))
                tree.request_scan(str(self.other))
                tree.request_scan(str(self.folder))
            a.refresh()
            row, other = a.rows[first.job], a.rows[second.job]
            self.assertTrue(row.isVisible() and other.isVisible())
            self.assertEqual(first.job.pending, 2)
            row.pause.click()
            self.assertTrue(first.job.paused)
            self.assertFalse(second.job.paused)
            other.stop.click()
            self.assertFalse(second.queue)
            self.assertTrue(first.queue)
            a.copy.click()
            a.clear.click()
            self.assertTrue(first.job.active and second.job.active)
            release.set()
            self.wait_for(lambda: first.active_key is None and not second.job.active)
            self.assertIn("Paused", first.job.display()[0])
            self.assertTrue(first.queue)
            row.pause.click()
            self.wait_for(lambda: not first.job.active)
            release.clear()
            second.request_scan(str(self.folder))
            second.request_scan(str(self.other))
            a.refresh()
            other.clear.click()
            self.assertFalse(second.queue)
            self.assertIsNotNone(second.active_key)
            release.set()
            self.wait_for(lambda: not second.job.active)
            a.refresh()
            self.assertFalse(other.isVisible() or row.isVisible())
            self.assertIn("Cleared", a.output.toPlainText())
            self.assertIn("Stopped", a.output.toPlainText())

    def test_refresh_superseded_and_status_priority(self):
        w = self.w
        a = w.activity
        started, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        def slow(*args):
            started.set()
            release.wait(10)
            return directory_snapshot(*args)
        with patch("filevoyager.file_model.directory_snapshot", slow):
            w.refresh_action.trigger()
            self.wait_for(started.is_set)
            self.wait_for(lambda: "Refreshing" in w.statusBar().currentMessage())
            self.assertFalse(a.isVisible())
            w.select_all_action.trigger()
            self.assertIn("Refreshing", w.statusBar().currentMessage())
            self.assertIn("1 selected", w.status.text())
            a.show()
            a.refresh()
            self.assertTrue(a.rows[w.files.list_job].isVisible())
            w.navigate(str(self.other))
            self.wait_for(lambda: w.current_path == str(self.other))
            self.assertFalse(w.files.list_job.active)
            release.set()
            self.wait_for(lambda: not w.pending_restore and not w.files.list_job.active)
        self.wait_for(lambda: not w.statusBar().currentMessage(), 8)
        self.assertIn("0 items", w.status.text())
        self.assertIn("Superseded", a.output.toPlainText())

    def test_pause_on_last_branch_does_not_block_later_scans(self):
        tree = self.w.folders
        tree.request_scan(str(self.folder))
        tree.pause()
        self.wait_for(lambda: not tree.job.active)
        self.assertFalse(tree.job.paused)
        tree.request_scan(str(self.other))
        self.wait_for(lambda: not tree.job.active and not tree.queue)
        self.assertEqual(tree.job.completed_branches, 1)

    def test_real_batch_counts_and_tree_refresh(self):
        target = self.other / "many"
        target.mkdir()
        for i in range(1030):
            (target / f"{i}.txt").touch()
        w = self.w
        samples = []
        w.files.rowsInserted.connect(
            lambda parent, first, last: samples.append(w.files.list_job.sample) if parent.isValid() else None)
        w.navigate(str(target))
        self.wait_for(lambda: w.current_path == str(target) and not w.pending_restore
                      and not w.files.list_job.active and not w.folders.job.active, 15)
        self.assertEqual(samples, [("Applying changes", n, 1030) for n in (0, 512, 1024)])
        self.assertEqual(w.files.list_job.sample, ("Applying changes", 1030, 1030))
        tree = w.folders
        tree.request_scan(str(target))
        tree.directory_changed(str(target))
        self.assertEqual(tree.job.pending, 1)
        self.wait_for(lambda: not tree.job.active)
        self.assertEqual(tree.job.completed_branches, 2)
        self.assertFalse(tree.dirty or tree.queue)
        self.assertIn("1,030 of 1,030", w.activity.output.toPlainText())

    def test_apply_counts_and_media_status(self):
        w = self.w
        a = w.activity
        a.show()
        job = w.files.length_job
        job.begin("Reading video durations", str(self.folder))
        for n in range(18001):
            job.report("Reading video durations", n, 20000)
        a.refresh()
        row = a.rows[job]
        self.assertEqual(row.bar.value(), 18000)
        self.assertIn("90%", row.bar.text())
        self.assertIsNone(job.controls)
        self.assertIn("18,000 of 20,000", w.statusBar().currentMessage())
        w.action_job.begin("Packing selected items…")
        a.refresh()
        self.assertEqual(w.statusBar().currentMessage(), "Packing selected items…")
        a.hide()
        w.action_job.finish()
        self.assertIn("Reading video durations", w.statusBar().currentMessage())
        job.finish()
