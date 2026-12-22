from pathlib import Path
from threading import Event
from unittest.mock import patch

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest

from support import QtCase
from filevoyager.filmstrip import FrameRequest, VideoSlider, sample_times
from filevoyager.preferences import FolderPreferences
from filevoyager.preview_dock import PreviewDock
from filevoyager.window import ExplorerWindow


VIDEO = str(Path(__file__).parent / "fixtures" / "preview-video.mp4")
LEFT = Qt.MouseButton.LeftButton


def poster(path, width, height):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.black)
    return image


class FilmstripTests(QtCase):
    def slider(self):
        slider = VideoSlider(QMediaPlayer())
        self.addCleanup(slider.close)
        self.addCleanup(slider.shutdown)
        slider.resize(901, 44)
        slider.setTracking(False)
        slider.show()
        slider.set_filmstrip(True)
        return slider

    def test_sampling_and_continuous_seek_before_first_frame(self):
        self.assertEqual(sample_times(30000, 500, 10), tuple(range(0, 30000, 5000)))
        self.assertEqual(sample_times(3000, 400, 10), (0, 750, 1500, 2250))
        self.assertEqual(len(sample_times(600000, 120, 10)), 2)
        self.assertEqual(sample_times(200, 400, 10), (0, 100))
        self.assertEqual(sample_times(100, 400, 10), (0,))
        slider = self.slider()
        slider.set_video(VIDEO, 600000)
        self.assertEqual(len(slider.times), 16)
        self.assertEqual(slider.times[-1], 562500)
        QTest.mousePress(slider, LEFT, pos=QPoint(450, 20))
        self.assertEqual(slider.value(), 300000)
        QTest.mouseMove(slider, QPoint(345, 20))
        self.assertEqual(slider.value(), 230000)
        QTest.mouseRelease(slider, LEFT, pos=QPoint(900, 20))
        self.assertEqual(slider.value(), 600000)
        QTest.mouseClick(slider, LEFT, pos=QPoint(0, 20))
        self.assertEqual(slider.value(), 0)
        self.assertFalse(slider.frames)
        slider.resize(900, 44)
        QTest.mouseClick(slider, LEFT, pos=QPoint(450, 20))
        self.assertEqual(slider.value(), 300000)

    def test_real_frames_resize_playback_and_toggle(self):
        dock = PreviewDock(poster)
        self.addCleanup(dock.close)
        self.addCleanup(dock.shutdown)
        dock.resize(440, 500)
        dock.show()
        slider = dock.seek_slider
        dock.set_item(VIDEO, True)
        self.wait_for(lambda: slider.isEnabled() and slider.maximum() == 3000)
        self.assertIsNone(slider.executor)
        slider.set_filmstrip(True)
        self.wait_for(lambda: len(slider.frames) == 4)
        self.assertEqual(slider.height(), 44)
        self.assertEqual(len({bytes(f.constBits()) for f in slider.frames.values()}), 4)
        self.assertEqual(dock.player.position(), 0)
        self.assertEqual(dock.player.playbackState(), QMediaPlayer.PlaybackState.StoppedState)
        first = slider.frames[0]
        dock.resize(210, 500)
        self.wait_for(lambda: len(slider.times) < 4)
        dock.resize(540, 500)
        self.wait_for(lambda: len(slider.times) == 4)
        self.assertIs(first, slider.frames[0])
        QTest.keyClick(slider, Qt.Key.Key_Right)
        self.wait_for(lambda: dock.player.position() == 1000)
        self.assertEqual(dock.player.playbackState(), QMediaPlayer.PlaybackState.PausedState)
        QTest.mouseClick(slider, LEFT, pos=QPoint(slider.width() // 2, 20))
        self.assertAlmostEqual(dock.player.position(), 1500, delta=5)
        dock.play_button.click()
        self.wait_for(lambda: slider.value() > 1600)
        slider.set_filmstrip(False)
        self.assertFalse(slider.frames)
        self.assertEqual(dock.player.playbackState(), QMediaPlayer.PlaybackState.PlayingState)
        self.wait_for(lambda: slider.value() > 1700)
        slider.set_filmstrip(True)
        self.wait_for(lambda: slider.future is not None)
        dock.hide()
        self.wait_for(lambda: slider.future is None)
        self.assertFalse(slider.frames)
        self.assertEqual(dock.player.playbackState(), QMediaPlayer.PlaybackState.PausedState)
        dock.show()
        self.wait_for(lambda: bool(slider.frames))
        dock.pause_when_hidden(False)
        self.assertFalse(slider.times)
        dock.pause_when_hidden(True)
        self.wait_for(lambda: bool(slider.frames))
        dock.set_item("")
        self.assertFalse(slider.times)
        self.assertFalse(slider.frames)

    def test_two_frame_video(self):
        import subprocess
        from filevoyager.media_runtime import FFMPEG_BIN

        video = self.root / "two-frames.mp4"
        subprocess.run([FFMPEG_BIN / "ffmpeg.exe", "-v", "error", "-i", VIDEO,
                        "-frames:v", "2", "-c:v", "copy", video], check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        dock = PreviewDock(poster)
        self.addCleanup(dock.close)
        self.addCleanup(dock.shutdown)
        dock.show()
        slider = dock.seek_slider
        slider.set_filmstrip(True)
        dock.set_item(str(video), True)
        self.wait_for(lambda: len(slider.frames) == 2)
        self.assertEqual(slider.times, (0, 100))
        self.assertNotEqual(slider.frames[0], slider.frames[100])

    def test_superseded_extraction_and_disable(self):
        slider = self.slider()
        started = Event()
        release = Event()
        calls = []

        def extract(request, path, timestamp):
            calls.append(path)
            started.set()
            release.wait(4)
            return poster(path, 160, 90)

        with patch.object(FrameRequest, "extract", extract):
            slider.set_video("old", 30000)
            self.wait_for(started.is_set)
            old = slider.request
            for i in range(100):
                slider.set_video(str(i), 30000)
            self.assertTrue(old.cancelled.is_set())
            self.assertEqual(calls, ["old"])
            release.set()
            self.wait_for(lambda: len(slider.frames) == 6)
            self.assertEqual(calls, ["old"] + ["99"] * 6)
            started.clear()
            release.clear()
            slider.set_video("next", 30000)
            self.wait_for(started.is_set)
            slider.set_filmstrip(False)
            release.set()
            self.wait_for(lambda: slider.future is None)
            self.assertFalse(slider.frames)
            self.assertFalse(slider.settle.isActive())
            self.assertEqual(calls.count("next"), 1)

    def test_preference_and_hidden_preview(self):
        def open_window():
            settings = QSettings(str(self.root / "preferences.ini"), QSettings.Format.IniFormat)
            w = ExplorerWindow(str(self.root), poster, preferences=FolderPreferences(settings))
            self.addCleanup(w.close)
            w.show()
            self.wait_for(lambda: w.current_path == str(self.root) and not w.pending_restore)
            return w

        w = open_window()
        self.assertFalse(w.filmstrip.isChecked())
        w.filmstrip.trigger()
        w.close()
        w = open_window()
        self.assertTrue(w.filmstrip.isChecked())
        dock = w.preview_dock
        self.assertTrue(dock.seek_slider.filmstrip)
        dock.hide()
        dock.set_item(VIDEO, True)
        QTest.qWait(220)
        self.assertIsNone(dock.seek_slider.executor)
        w.filmstrip.trigger()
        w.close()
        self.assertFalse(open_window().filmstrip.isChecked())
