"""Bounded worker progress and session logging for the Activity dock."""
from collections import deque
from contextvars import Context, ContextVar
import logging
from time import monotonic

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QDockWidget, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)


logger = logging.getLogger("filevoyager")
logger.setLevel(logging.INFO)
current_job = ContextVar("current_job", default=None)


class Job(QObject):
    """One queue owner. Workers replace one immutable sample, never enqueue UI events."""

    stop_only = False
    finished = Signal(object, str)
    changed = Signal()

    def __init__(self, name, priority, controls=None):
        super().__init__()
        self.name = name
        self.priority = priority
        self.controls = controls
        self.active = False
        self.sample = ("Idle", None, None)
        self.paused = False
        self.ending = ""
        self.pending = 0
        self.completed_branches = 0

    def begin(self, stage, path=""):
        self.completed_branches = 0
        self.started = monotonic()
        self.path = path
        self.sample = (stage, None, None)
        self.active = True
        self.paused = False
        self.ending = ""
        logger.info("%s · %s %s", self.name, stage, path)

    def submit(self, executor, operation, *args):
        context = Context()
        context.run(current_job.set, self)
        return executor.submit(context.run, operation, *args)

    def report(self, stage, done=None, total=None):
        if stage != self.sample[0]:
            logger.info("%s · %s %s", self.name, stage, self.path)
        self.sample = (stage, done, total)

    def finish(self, outcome="Completed"):
        if self.active:
            self.active = False
            self.paused = False
            logger.info("%s · %s · %s %s", self.name, outcome, self.display()[0], self.path)
            self.finished.emit(self, outcome)

    def display(self):
        stage, done, total = self.sample
        if self.ending:
            stage = self.ending
            done = total = None
        elif self.paused:
            stage = "Paused · " + stage
        if done is not None:
            stage += f" {done:,}"
            if total is not None:
                stage += f" of {total:,}"
        if self.controls is not None and (not self.stop_only or self.path or self.ending):
            stage += " · " + self.controls.queue_summary()
        return stage, done, total


class SessionLog(logging.Handler):
    def __init__(self):
        super().__init__()
        self.pending = deque(maxlen=2000)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))

    def emit(self, record):
        self.pending.append(self.format(record))


class QueueRow(QWidget):
    def __init__(self, job):
        super().__init__()
        self.job = job
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.label, 3)
        self.elapsed = QLabel()
        layout.addWidget(self.elapsed)
        self.bar = QProgressBar()
        self.bar.setAccessibleName(job.name)
        layout.addWidget(self.bar, 2)
        if job.stop_only:
            self.stop = QPushButton("Stop")
            self.stop.setToolTip("Stop after the current item")
            self.stop.clicked.connect(lambda: self.invoke("stop"))
            layout.addWidget(self.stop)
        elif job.controls is not None:
            self.pause = QPushButton("Pause")
            self.stop = QPushButton("Stop")
            self.clear = QPushButton("Clear")
            for button, action in ((self.pause, "pause"), (self.stop, "stop"), (self.clear, "clear")):
                button.clicked.connect(lambda checked, action=action: self.invoke(action))
                layout.addWidget(button)
            self.pause.setToolTip("Hold waiting items after active work finishes")
            self.stop.setToolTip("Cancel active work and remove waiting items")
            self.clear.setToolTip("Remove waiting items and finish active work")

    def invoke(self, action):
        getattr(self.job.controls, action)()
        self.job.changed.emit()

    def refresh(self):
        job = self.job
        stage, done, total = job.display()
        title = f"{job.name} · {stage}"
        path = job.path
        if path:
            title += " · " + path
        self.label.setToolTip(title)
        if job.stop_only and path:
            # Elide the path first so stage and queue information stay visible.
            phase = job.ending or job.sample[0]
            prefix = f"{job.name} · {phase} · {job.controls.queue_summary()} · "
            metrics = self.label.fontMetrics()
            available = max(0, self.label.width() - metrics.horizontalAdvance(prefix))
            title = prefix + metrics.elidedText(path, Qt.TextElideMode.ElideMiddle, available)
        self.label.setText(self.label.fontMetrics().elidedText(
            title, Qt.TextElideMode.ElideMiddle, self.label.width()))
        seconds = int(monotonic() - job.started)
        self.elapsed.setText(f"{seconds // 60}:{seconds % 60:02}")
        if total is None:
            self.bar.setRange(0, 0)
        elif total > 2_147_483_647:
            # QProgressBar uses signed 32-bit values even when a download is larger.
            self.bar.setRange(0, 1000)
            self.bar.setValue(done * 1000 // total)
            self.bar.setFormat(f"{done:,} / {total:,}  %p%")
        else:
            self.bar.setRange(0, max(total, 1))
            self.bar.setValue(done if total else 1)
            self.bar.setFormat(f"{done:,} / {total:,}  %p%")
        if job.stop_only:
            self.stop.setEnabled(job.controls.can_stop())
        elif job.controls is not None:
            self.pause.setText("Resume" if job.paused else "Pause")
            self.pause.setEnabled(not job.ending)
            self.clear.setEnabled(not job.ending)
            self.stop.setEnabled(job.controls.can_stop() and job.ending != "Stopping")


class Activity(QDockWidget):
    def __init__(self, parent):
        super().__init__("Activity", parent)
        self.setObjectName("Activity")
        self.setWidget(QWidget())
        layout = QVBoxLayout(self.widget())
        self.queues = QVBoxLayout()
        layout.addLayout(self.queues)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.follow = QPushButton("Follow")
        self.follow.setCheckable(True)
        self.follow.setChecked(True)
        self.copy = QPushButton("Copy logs")
        self.clear = QPushButton("Clear logs")
        for button in (self.follow, self.copy, self.clear):
            controls.addWidget(button)
        controls.addStretch()
        self.output = QPlainTextEdit()
        self.output.setAccessibleName("Activity log")
        self.output.setReadOnly(True)
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.output.setMaximumBlockCount(2000)
        layout.addWidget(self.output)
        self.follow.toggled.connect(self.follow_end)
        self.copy.clicked.connect(self.copy_logs)
        self.clear.clicked.connect(self.clear_logs)
        self.window_status = parent.statusBar()
        self.handler = SessionLog()
        logging.getLogger().addHandler(self.handler)
        self.rows = {}
        self.dismiss_notice()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.refresh)
        self.clock.start(80)

    def watch(self, job):
        row = QueueRow(job)
        row.hide()
        self.queues.addWidget(row)
        self.rows[job] = row
        job.finished.connect(self.completed)
        job.changed.connect(self.refresh)

    def unwatch(self, job):
        job.finished.disconnect(self.completed)
        job.changed.disconnect(self.refresh)
        row = self.rows.pop(job)
        self.queues.removeWidget(row)
        row.deleteLater()

    def completed(self, job, outcome):
        if outcome != "Superseded" and job.priority < 50:
            self.notify(f"{job.name} · {outcome}", job.priority)
        else:
            self.rows[job].hide()
            self.refresh()

    def dismiss_notice(self):
        self.notice = (0, 0, "")

    def notify(self, message, priority, seconds=1.5):
        if self.notice[0] <= monotonic() or priority >= self.notice[1]:
            self.notice = (monotonic() + seconds, priority, message)
        self.refresh()

    def refresh(self):
        self.flush_logs()
        expires, priority, message = self.notice
        if expires <= monotonic():
            priority, message = 0, ""
        for job, row in self.rows.items():
            row.setVisible(job.active)
            if job.active:
                row.refresh()
                if job.priority >= priority:
                    priority = job.priority
                    message = job.display()[0]
        bar = self.window_status
        if message != bar.currentMessage():
            if message:
                bar.showMessage(message)
            else:
                bar.clearMessage()

    def follow_end(self, checked):
        if checked:
            scroll = self.output.verticalScrollBar()
            scroll.setValue(scroll.maximum())

    def flush_logs(self):
        queue = self.handler.pending
        if not queue:
            return
        scroll = self.output.verticalScrollBar()
        position = scroll.value()
        removed = max(0, self.output.blockCount() + len(queue) - self.output.maximumBlockCount())
        self.output.appendPlainText("\n".join(queue.popleft() for _ in range(len(queue))))
        if self.follow.isChecked():
            self.follow_end(True)
        else:
            scroll.setValue(max(0, position - removed))

    def copy_logs(self):
        self.flush_logs()
        QApplication.clipboard().setText(self.output.toPlainText())

    def clear_logs(self):
        self.handler.pending.clear()
        self.output.clear()

    def shutdown(self):
        self.clock.stop()
        logging.getLogger().removeHandler(self.handler)
        self.handler.close()
