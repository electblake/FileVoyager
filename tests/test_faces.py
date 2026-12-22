"""Face filtering, CPU model and Activity lifecycle."""
from pathlib import Path
from threading import Event
from unittest.mock import patch

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest

from support import QtCase
from filevoyager.preferences import FolderPreferences
from filevoyager.window import ExplorerWindow


def thumbnail(path, width, height):
    image = QImage(str(Path(__file__).parent / "fixtures" / "astronaut.png"))
    if Path(path).stem == "zero":
        image.fill(Qt.GlobalColor.black)
    if Path(path).stem == "pair":
        pair = QImage(384, 192, image.format())
        painter = QPainter(pair)
        painter.drawImage(0, 0, image)
        painter.drawImage(192, 0, image)
        painter.end()
        return pair
    return image


class DetectionTests(QtCase):
    def setUp(self):
        self.folder = self.root / self._testMethodName
        self.folder.mkdir()
        self.ini = str(self.folder.with_suffix(".ini"))

    def open(self, loader=thumbnail, grid=False):
        prefs = FolderPreferences(QSettings(self.ini, QSettings.Format.IniFormat))
        path = str(self.folder)
        prefs.save(path, prefs.load(path, grid))
        w = ExplorerWindow(path, loader, preferences=prefs)
        w.show()
        self.addCleanup(w.close)
        self.wait_for(lambda: w.current_path == path and w.files.current.loaded and not w.pending_restore)
        return w

    def test_real_cpu_presence_and_preferences(self):
        for suffix in (".png", ".mp4"):
            for name in ("zero", "one", "pair"):
                (self.folder / (name + suffix)).touch()
        (self.folder / "other.txt").touch()
        w = self.open()
        f = w.faces
        rows = lambda: w.model.rowCount(w.details.rootIndex())
        QTest.qWait(240)
        self.assertFalse(w.detection.isEnabled())
        self.assertEqual(w.detection.currentText(), "All Detections")
        self.assertIsNone(f.executor)
        self.assertIsNone(f.job)
        self.assertEqual(rows(), 7)
        w.size_filter.choose(0)
        w.sort_direction.setCurrentIndex(1)
        order = w.sort_direction.currentIndex()
        w.enable_faces.trigger()
        w.detection.setCurrentIndex(1)
        self.assertEqual(rows(), 0)
        self.wait_for(lambda: len(f.cache) == 6)
        self.assertEqual(f.analyzer.detector.session.get_providers(), ["CPUExecutionProvider"])
        self.assertEqual(rows(), 4)
        self.assertEqual({r.name for r, found in w.model.detections.items() if found}, {"pair.mp4", "one.mp4", "one.png", "pair.png"})
        self.assertEqual(len(list(w.model.tile_ratios(w.details.rootIndex()))), 4)
        self.assertEqual(w.detection.currentText(), "Faces")
        w.detection.setCurrentText("Without Faces")
        self.assertEqual(rows(), 2)
        self.assertEqual({w.model.index(i, 0, w.details.rootIndex()).data() for i in range(rows())},
                         {"zero.mp4", "zero.png"})
        self.assertEqual(len(list(w.model.tile_ratios(w.details.rootIndex()))), 2)
        w.detection.setCurrentIndex(0)
        self.assertEqual(rows(), 7)
        w.detection.setCurrentIndex(1)
        w.enable_faces.trigger()
        self.assertEqual(rows(), 7)
        self.assertTrue(w.size_filter.checks[0].isChecked())
        self.assertEqual(w.sort_direction.currentIndex(), order)
        self.assertIsNone(f.executor)
        w.enable_faces.trigger()
        self.wait_for(lambda: not f.timer.isActive())
        self.assertEqual(f.cached, 6)
        w.detection.setCurrentText("Without Faces")
        self.assertEqual(rows(), 2)
        self.assertIsNone(f.analyzer.detector)
        w.close()
        reopened = self.open()
        self.assertTrue(reopened.detection.isEnabled())
        self.assertEqual(reopened.detection.currentIndex(), 0)
        self.wait_for(lambda: len(reopened.faces.cache) == 6)
        reopened.enable_faces.trigger()
        reopened.close()
        disabled = self.open()
        self.assertFalse(disabled.enable_faces.isChecked())
        self.assertIsNone(disabled.faces.executor)

    def test_without_faces_updates_while_scanning(self):
        for i in range(12):
            (self.folder / f"{i}.png").touch()
        (self.folder / "note.txt").touch()
        w = self.open()
        rows = lambda: w.model.rowCount(w.details.rootIndex())
        with patch("filevoyager.retinaface.FaceDetector") as factory:
            factory.return_value.return_value = False
            w.enable_faces.trigger()
            w.detection.setCurrentText("Without Faces")
            self.assertEqual(rows(), 0)
            self.wait_for(lambda: 0 < rows() < 12)
            w.detection.setCurrentText("Faces")
            self.assertEqual(rows(), 0)
            w.detection.setCurrentText("Without Faces")
            self.wait_for(lambda: rows() == 12)
            self.assertEqual(factory.return_value.call_count, 12)
            w.enable_faces.trigger()
            self.assertEqual(rows(), 13)

    def test_disable_navigation_and_late_result(self):
        other = self.folder / "next"
        other.mkdir()
        (other / "zero.mp4").touch()
        for i in range(25):
            (self.folder / f"{i}.png").touch()
        started, release = Event(), Event()
        calls = []

        def load(path, width, height):
            calls.append(path)
            started.set()
            release.wait(4)
            return thumbnail(path, width, height)

        w = self.open(load)
        f = w.faces
        w.enable_faces.trigger()
        w.detection.setCurrentIndex(1)
        self.wait_for(started.is_set)
        w.detection.setCurrentText("Without Faces")
        self.assertEqual(w.model.rowCount(w.details.rootIndex()), 0)
        old = f.job
        self.assertIn("1 active · 24 pending", old.display()[0])
        with self.assertLogs("filevoyager") as log:
            w.enable_faces.trigger()
            self.assertEqual(w.detection.currentIndex(), 0)
            self.assertFalse(w.detection.isEnabled())
            release.set()
            self.wait_for(lambda: f.executor is None)
        self.assertIn("Face detection · Stopped", str(log.output))
        self.assertNotIn(old, w.activity.rows)
        self.assertFalse(f.cache)
        self.assertEqual(len(calls), 1)
        started.clear()
        release.clear()
        w.enable_faces.trigger()
        self.wait_for(started.is_set)
        w.navigate(str(other))
        for _ in range(4):
            w.enable_faces.trigger()
        self.wait_for(lambda: w.current_path == str(other))
        release.set()
        self.wait_for(lambda: len(f.cache) == 1)
        self.assertEqual(len(calls), 3)
        self.assertFalse(any(w.model.detections.values()))
        self.assertEqual(next(iter(f.cache)).name, "zero.mp4")

    def test_visible_priority_pause_scroll_and_offscreen(self):
        for i in range(105):
            (self.folder / f"{i:03}.png").touch()
        calls = []

        def load(path, width, height):
            calls.append(path)
            return thumbnail(path, width, height)

        w = self.open(load, grid=True)
        w.resize(850, 550)
        bar = w.grid.verticalScrollBar()
        self.wait_for(lambda: bar.maximum() > 0)
        bar.setValue(bar.maximum())
        self.wait_for(lambda: w.thumbnails.completed and not w.thumbnails.active
                      and not w.thumbnails.pending and not w.thumbnails.refresh_timer.isActive())
        initial = len(calls)
        f = w.faces
        with patch("filevoyager.retinaface.FaceDetector") as factory:
            factory.return_value.return_value = True
            w.enable_faces.trigger()
            self.wait_for(lambda: bool(f.cache))
            self.assertGreater(int(Path(next(iter(f.cache)).name).stem), 0)
            self.assertEqual(len(calls), initial)
            f.pause()
            self.wait_for(lambda: not f.future)
            count = len(f.cache)
            bar.setValue(0)
            QTest.qWait(300)
            self.assertEqual(len(f.cache), count)
            f.pause()
            for i in range(10):
                bar.setValue(bar.maximum() * i // 10)
                QTest.qWait(30)
            self.assertEqual(len(f.cache), count)
            w.detection.setCurrentIndex(1)
            self.wait_for(lambda: count < w.model.rowCount(w.grid.rootIndex()) < 105)
            self.wait_for(lambda: len(f.cache) == 105, 10)
            self.assertIsNone(f.job)
            self.assertEqual(w.model.rowCount(w.grid.rootIndex()), 105)
            self.assertEqual(factory.return_value.call_count, 105)

    def test_activity_clear_finishes_one_stop_discards_one(self):
        for i in range(10):
            (self.folder / f"{i}.png").touch()
        started, release = Event(), Event()
        calls = []

        def analyze(image):
            calls.append(image)
            started.set()
            release.wait(4)
            return True

        w = self.open()
        f = w.faces
        with patch("filevoyager.retinaface.FaceDetector", return_value=analyze):
            w.enable_faces.trigger()
            self.wait_for(started.is_set)
            job = f.job
            w.activity.rows[job].clear.click()
            release.set()
            self.wait_for(lambda: f.job is None)
            self.assertNotIn(job, w.activity.rows)
            self.assertEqual(len(f.cache), 1)
            self.assertEqual(job.sample, ("Analyzed", 1, 10))
            started.clear()
            release.clear()
            w.enable_faces.trigger()
            w.enable_faces.trigger()
            self.wait_for(started.is_set)
            self.assertIn("1 cached", f.job.display()[0])
            w.activity.rows[f.job].stop.click()
            release.set()
            self.wait_for(lambda: f.job is None)
            self.assertEqual(len(f.cache), 1)
            self.assertEqual(len(calls), 2)
            self.assertTrue(w.enable_faces.isChecked())

    def test_changed_media_and_masonry_orientation(self):
        portrait = self.folder / "one.png"
        square = self.folder / "two.png"
        image = thumbnail(str(square), 192, 192)
        image.copy(60, 0, 96, 192).save(str(portrait))
        image.save(str(square))
        w = self.open()
        w.switch_view("masonry")
        w.orientation.setCurrentIndex(1)
        self.wait_for(lambda: w.model.orientation == "Portrait")
        w.enable_faces.trigger()
        w.detection.setCurrentIndex(1)
        self.wait_for(lambda: len(w.faces.cache) == 1)
        self.assertEqual(w.model.rowCount(w.grid.rootIndex()), 1)
        self.assertEqual(next(iter(w.model.detections)).name, "one.png")
        w.enable_faces.trigger()
        self.assertEqual(w.orientation.currentText(), "Portrait")
        self.assertEqual(w.model.rowCount(w.grid.rootIndex()), 1)
        w.orientation.setCurrentIndex(0)
        image.copy(0, 0, 96, 96).save(str(portrait))
        w.refresh_action.trigger()
        self.wait_for(lambda: any(r.name == portrait.name and r.size == portrait.stat().st_size
                                  for r in w.files.current.records))
        w.enable_faces.trigger()
        self.wait_for(lambda: len(w.faces.cache) == 3)
        self.assertEqual(w.faces.cached, 0)
