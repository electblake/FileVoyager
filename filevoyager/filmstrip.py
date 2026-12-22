"""Optional video timeline. Only one thumbnail request can be outstanding."""
from concurrent.futures import ThreadPoolExecutor
from math import ceil
import subprocess
from threading import Event

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtMultimedia import QMediaMetaData
from PySide6.QtWidgets import QSlider

from filevoyager.media_runtime import FFMPEG_BIN


def sample_times(duration, width, frame_rate):
    # Choose from a stable set so resizing never needs more than 16 frames.
    count = min(16, max(4, ceil(duration / 5000)))
    if duration < 5000:
        count = min(count, round(duration * frame_rate / 1000))
        if count <= 1:
            return (0,)
    slots = min(count, max(2, width // 56))
    return tuple(round(i * (count - 1) / (slots - 1)) * duration // count
                 for i in range(slots))


class FrameRequest:
    process = None

    def __init__(self):
        self.cancelled = Event()

    def cancel(self):
        self.cancelled.set()
        process = self.process
        if process is not None:
            process.kill()

    def extract(self, path, timestamp):
        command = [
            FFMPEG_BIN / "ffmpeg.exe", "-nostdin", "-v", "error", "-threads", "1",
            "-ss", f"{timestamp / 1000:.3f}", "-i", path, "-map", "0:V:0",
            "-filter_threads", "1", "-vf",
            "scale=160:90:force_original_aspect_ratio=increase,crop=160:90",
            "-frames:v", "1", "-threads", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        with subprocess.Popen(command, stdout=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS) as proc:
            self.process = proc
            if self.cancelled.is_set():
                proc.kill()
            pixels, _ = proc.communicate()
            self.process = None
            if self.cancelled.is_set():
                return
            subprocess.CompletedProcess(command, proc.returncode).check_returncode()
            data = memoryview(pixels).cast("B", (90, 160, 3))
            return QImage(data, 160, 90, 480, QImage.Format.Format_RGB888).copy()


class VideoSlider(QSlider):
    def __init__(self, player):
        super().__init__(Qt.Orientation.Horizontal)
        self.player = player
        self.filmstrip = False
        self.preview_visible = True
        self.path = ""
        self.frames = {}
        self.times = ()
        self.executor = self.future = None
        self.poll = QTimer(self)
        self.poll.setInterval(16)
        self.poll.timeout.connect(self.collect)
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(100)
        self.settle.timeout.connect(self.dispatch)

    def set_filmstrip(self, enabled):
        self.filmstrip = enabled
        self.reset_frames()
        self.updateGeometry()
        self.layout_frames()

    def set_preview_visible(self, visible):
        self.preview_visible = visible
        if visible:
            self.layout_frames()
        else:
            self.reset_frames()

    def set_video(self, path, duration):
        self.reset_frames()
        self.path = path
        self.setRange(0, duration)
        self.layout_frames()

    def reset_frames(self):
        self.settle.stop()
        if self.future is not None and not self.request.cancelled.is_set():
            self.request.cancel()
        self.frames.clear()
        self.times = ()
        self.update()

    def layout_frames(self):
        if self.filmstrip and self.preview_visible and self.isVisible() and self.path and self.maximum():
            rate = self.player.metaData().value(QMediaMetaData.Key.VideoFrameRate)
            self.times = sample_times(self.maximum(), self.width(), rate)
            self.settle.start()
            self.update()

    def dispatch(self):
        if self.future is not None or self.settle.isActive():
            return
        for timestamp in self.times:
            if timestamp not in self.frames:
                if self.executor is None:
                    self.executor = ThreadPoolExecutor(1, thread_name_prefix="filmstrip")
                self.timestamp = timestamp
                self.request = FrameRequest()
                self.future = self.executor.submit(self.request.extract, self.path, timestamp)
                self.poll.start()
                return

    def collect(self):
        if self.future.done():
            self.poll.stop()
            future, self.future = self.future, None
            frame = future.result()
            if not self.request.cancelled.is_set():
                self.frames[self.timestamp] = frame
                self.update()
            self.dispatch()

    def shutdown(self):
        self.reset_frames()
        self.poll.stop()
        if self.executor is not None:
            self.executor.shutdown()
            if self.future is not None:
                self.future.result()
                self.future = None

    def showEvent(self, event):
        super().showEvent(event)
        self.layout_frames()

    def hideEvent(self, event):
        self.reset_frames()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout_frames()

    def sizeHint(self):
        size = super().sizeHint()
        if self.filmstrip:
            size.setHeight(44)
        return size

    def paintEvent(self, event):
        if not self.filmstrip:
            return super().paintEvent(event)
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.palette().dark())
        for i, timestamp in enumerate(self.times):
            left = i * self.width() // len(self.times)
            right = (i + 1) * self.width() // len(self.times)
            if timestamp in self.frames:
                frame = self.frames[timestamp]
                target = QRect(left, 0, right - left, self.height())
                crop = frame.size().scaled(target.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding)
                source = QRect(0, 0, round(target.width() * frame.width() / crop.width()),
                               round(target.height() * frame.height() / crop.height()))
                source.moveCenter(frame.rect().center())
                painter.drawImage(target, frame, source)
        if self.maximum():
            x = round(self.sliderPosition() * (self.width() - 1) / self.maximum())
            painter.fillRect(x - 2, 0, 5, self.height(), Qt.GlobalColor.black)
            painter.fillRect(x - 1, 0, 3, self.height(), Qt.GlobalColor.white)
        if self.hasFocus():
            painter.setPen(self.palette().highlight().color())
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def seek_at(self, event):
        last = self.width() - 1
        x = min(max(0, event.position().x()), last)
        self.setValue(self.maximum() if x == last else round(self.maximum() * x / (2 * (self.width() // 2))))

    def mousePressEvent(self, event):
        if not self.filmstrip or event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        self.setSliderDown(True)
        self.seek_at(event)

    def mouseMoveEvent(self, event):
        if not self.filmstrip or not self.isSliderDown():
            return super().mouseMoveEvent(event)
        self.seek_at(event)

    def mouseReleaseEvent(self, event):
        if not self.filmstrip or event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        self.seek_at(event)
        self.setSliderDown(False)
