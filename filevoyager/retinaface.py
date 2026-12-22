"""CPU-only RetinaFace MobileNet 0.25 thumbnail classification."""
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


class FaceDetector:
    def __init__(self):
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(
            str(Path(__file__).with_name("retinaface-mobile.onnx")),
            sess_options=options, providers=["CPUExecutionProvider"])

    def __call__(self, image):
        thumb = image.scaled(192, 192, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_BGR888)
        w, h = thumb.width(), thumb.height()
        pixels = np.frombuffer(thumb.constBits(), np.uint8).reshape(h, thumb.bytesPerLine())
        bgr = np.empty((1, 3, 192, 192), dtype=np.float32)
        bgr[0] = np.array([104, 117, 123])[:, None, None]
        x, y = (192 - w) // 2, (192 - h) // 2
        bgr[0, :, y:y+h, x:x+w] = pixels[:, :w*3].reshape(h, w, 3).transpose(2, 0, 1)
        return bool(self.session.run(None, {"bgr": bgr})[0][0] > 0.8)
