from concurrent.futures import Future
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QSettings
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QPushButton

from support import QtCase
from test_browser import image_result
from filevoyager import updates
from filevoyager.image_processors import similarity
from filevoyager.preferences import FolderPreferences
from filevoyager.similarity_jobs import AnalysisProgress, AnalysisSettings, analyze_folder
from filevoyager.window import ExplorerWindow


class AnalysisUpdateActivityTests(QtCase):
    def setUp(self):
        self.folder = self.root / self._testMethodName
        self.folder.mkdir()
        for name in ("a.jpg", "b.jpg", "c.png", "d.webp", "notes.txt"):
            (self.folder / name).touch()
        (self.folder / "folder.jpg").mkdir()
        settings = QSettings(str(self.folder.with_suffix(".ini")), QSettings.Format.IniFormat)
        w = self.w = ExplorerWindow(str(self.folder), image_result, preferences=FolderPreferences(settings))
        self.addCleanup(w.close)
        w.show()
        self.activity = w.activity
        self.activity.show()
        self.wait_for(lambda: w.current_path and not w.pending_restore)
        self.dock = w.similarity_dock
        self.job = self.dock.job
        self.row = self.activity.rows[self.job]
        self.orders = QSignalSpy(self.dock.orderReady)
        self.release = Event()
        self.addCleanup(self.release.set)

    def check_stage(self, stage, done):
        self.wait_for(lambda: self.job.sample == (stage, done, 4), 20)
        self.activity.refresh()
        self.assertTrue(self.row.isVisible())
        self.assertIn(stage, self.dock.status.text())
        self.assertIn(stage, self.row.label.text())
        for bar in (self.row.bar, self.dock.progress_bar):
            self.assertEqual((bar.value(), bar.maximum()), (done, 4))
        self.assertEqual([b.text() for b in self.row.findChildren(QPushButton)], ["Stop"])

    def test_stop_extraction_with_concurrent_update_check(self):
        calls = []

        def load(path, width, height):
            calls.append(path)
            if len(calls) == 2:
                self.release.wait(20)
            return image_result(path, width, height)

        self.dock.load_thumbnail = load
        self.dock.cluster_button.click()
        self.assertEqual(self.job.sample, ("Enumerating media", None, None))
        self.check_stage("Analyzing thumbnails", 1)
        self.w.show_updates()
        dialog = self.w.update_dialog
        pending = Future()
        with patch.object(dialog.executor, "submit", return_value=pending) as submit:
            dialog.check_button.click()
            dialog.check_button.click()
            submit.assert_called_once_with(updates.latest_release)
        self.activity.refresh()
        check = self.activity.rows[dialog.job]
        self.assertTrue(check.isVisible() and self.row.isVisible())
        self.assertEqual(check.bar.maximum(), 0)
        self.assertEqual(dialog.progress.maximum(), 0)
        self.assertFalse(check.findChildren(QPushButton))
        pending.set_result({"tag_name": "v" + dialog.current_version})
        self.wait_for(lambda: not dialog.job.active)
        self.assertFalse(check.isVisible())
        self.assertTrue(self.row.isVisible())
        self.assertIn("up to date", dialog.status.text())
        dialog.reject()
        self.assertNotIn(dialog.job, self.activity.rows)
        self.row.stop.click()
        self.assertTrue(self.dock.cancel_event.is_set())
        self.assertFalse(self.dock.cancel_button.isEnabled())
        self.release.set()
        self.wait_for(lambda: self.dock.future is None)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.orders.count(), 0)
        self.assertFalse(self.row.isVisible())
        self.assertIn("Similarity · Stopped", self.activity.output.toPlainText())

    def test_stop_inside_dbscan_and_restart(self):
        original = similarity.dbscan_labels

        def cluster(vectors, *, cancel, progress, **options):
            def report(count, total):
                progress(count, total)
                if count == 2:
                    self.release.wait(20)
            return original(vectors, cancel=cancel, progress=report, **options)

        with patch.object(similarity, "dbscan_labels", cluster):
            self.dock.cluster_button.click()
            self.check_stage("Clustering media", 2)
            self.row.stop.click()
            self.release.set()
            self.wait_for(lambda: self.dock.future is None)
        self.assertEqual(self.orders.count(), 0)
        self.assertFalse(self.job.active)
        self.dock.cluster_button.click()
        self.wait_for(lambda: self.dock.future is None)
        self.assertEqual(self.job.sample, ("Clustering media", 4, 4))
        self.assertEqual(self.orders.count(), 1)
        self.assertIn("clusters", self.activity.output.toPlainText())

    def test_reference_comparison_and_superseded_folder(self):
        original = similarity.EUCLIDEAN_COMPARISON

        def compare(reference, vectors):
            self.release.wait(20)
            return original(reference, vectors)

        reference = (self.folder / "b.jpg").as_posix()
        with patch.object(similarity, "EUCLIDEAN_COMPARISON", compare):
            self.dock.start(reference)
            self.check_stage("Comparing media", 0)
            self.assertIn("b.jpg", self.row.label.toolTip())
            self.release.set()
            self.wait_for(lambda: self.dock.future is None)
            self.assertEqual(self.orders.count(), 1)
            self.assertEqual(self.job.sample, ("Comparing media", 4, 4))
            self.release.clear()
            self.dock.start(reference)
            self.check_stage("Comparing media", 0)
            self.w.navigate(str(self.folder / "folder.jpg"))
            self.assertFalse(self.row.isVisible())
            self.release.set()
            self.wait_for(lambda: self.dock.future is None and not self.w.pending_restore)
        self.assertEqual(self.orders.count(), 1)
        self.assertIsNone(self.w.model.ranks)

    def test_batched_comparison_keeps_distances_and_stable_order(self):
        folder = self.root / "comparison"
        folder.mkdir()
        for i in range(1025):
            (folder / f"{i:04}.png").touch()
        progress = AnalysisProgress()
        samples = []
        batches = []
        original = similarity.EUCLIDEAN_COMPARISON

        def compare(reference, vectors):
            samples.append(progress.state)
            batches.append(vectors)
            return original(reference, vectors)

        def thumbnail(path, width, height):
            return image_result(path, int(Path(path).stem) % 17 + 1, 8)

        settings = AnalysisSettings(weights=(1, 0, 0, 0, 0, 1))
        reference = (folder / "0512.png").as_posix()
        with patch.object(similarity, "EUCLIDEAN_COMPARISON", compare):
            result = analyze_folder(str(folder), settings, reference, Event(), progress, thumbnail)
        self.assertEqual(samples, [("Comparing media", n, 1025) for n in (0, 512, 1024)])
        self.assertEqual(progress.state, ("Comparing media", 1025, 1025))
        vectors = np.concatenate(batches)
        expected = original(vectors[512], vectors)
        self.assertTrue(np.isfinite(expected).all())
        np.testing.assert_array_equal(result.distances, expected)
        np.testing.assert_array_equal(result.order, np.argsort(expected, kind="stable"))

    def test_download_counts_and_single_handoff(self):
        for size in (None, 4_000_000_000, 2097155):
            self.w.show_updates()
            dialog = self.w.update_dialog
            dialog.release_version = "9.0.0"
            dialog.asset = {"name": "setup.exe"}
            if size is not None:
                dialog.asset["size"] = size
            pending = Future()
            with patch.object(dialog.executor, "submit", return_value=pending) as submit:
                dialog.download()
                dialog.download_button.click()
                submit.assert_called_once_with(updates.download_release, dialog.asset, dialog.transferred)
            dialog.transferred[0] = 1048576
            dialog.poll()
            self.activity.refresh()
            row = self.activity.rows[dialog.job]
            self.assertTrue(row.isVisible())
            self.assertIn("1,048,576", row.label.toolTip())
            self.assertIn("1,048,576", dialog.status.text())
            if size is None:
                self.assertEqual((row.bar.maximum(), dialog.progress.maximum()), (0, 0))
            else:
                self.assertIn(f"{size:,}", row.label.toolTip())
                self.assertEqual(dialog.progress.value(), 1048576 * 1000 // size)
            dialog.transferred[0] = size or 2097155
            installer = self.folder / "setup.exe"
            pending.set_result(installer)
            self.wait_for(lambda: dialog.install_button.isEnabled())
            self.assertFalse(row.isVisible())
            self.assertEqual(dialog.job.sample[1:], (dialog.transferred[0], size))
            with patch.object(updates, "install_after_exit") as handoff, patch.object(self.w, "close") as close:
                dialog.install_button.click()
                handoff.assert_called_once_with(installer)
                close.assert_called_once()
            self.assertNotIn(dialog.job, self.activity.rows)
            self.assertIn("Installer scheduled", self.activity.output.toPlainText())
