# Face detection

View → Enable face detection starts a local scan. The app remembers this setting and starts with All Detections on each launch. Faces shows thumbnails with a detected face. Without Faces shows only analyzed thumbnails where no face was detected. Files with pending or failed analyses have no cached classification. Videos use the Windows Shell representative thumbnail. The detector never seeks through a video.

The worker reuses cached thumbnail pixels or requests a 192-pixel Shell thumbnail. A session LRU holds up to 65,536 results keyed by the immutable file record including path, modification time and size. Refresh (F5) rescans metadata after in-place edits that Windows doesn't announce. Replacements with identical metadata can retain a result until restart.

One worker and one CPU inference thread process one item at a time. Visible thumbnails take priority. Scrolling defers new analyses for 180 ms. The viewport snapshot holds up to 128 candidates and the remaining scan walks the existing folder snapshot. Stop discards an in-flight result. Clear lets it finish. Disabling detection releases the session once any active operation returns.

## Model

[RetinaFace MobileNet 0.25](https://github.com/biubug6/Pytorch_Retinaface) via [facexlib](https://github.com/xinntao/facexlib), MIT notices in filevoyager/retinaface-LICENSE.txt. [Checkpoint](https://github.com/xinntao/facexlib/releases/download/v0.1.0/detection_mobilenet0.25_Final.pth) SHA-256 `2979b33ffafda5d74b6948cd7a5b9a7a62f62b949cef24e95fd15d2883a65220`.

Exported with facexlib 0.3.0 and PyTorch 2.12.0 using the following code with the checkpoint in build/. FileVoyager runs only the ONNX graph, using CPUExecutionProvider. Input is centered, aspect-preserving BGR with mean-color padding. The maximum face probability across anchors must exceed 0.8. This asks only whether any anchor qualifies, so the graph omits box decoding, landmarks and non-maximum suppression.

```python
from pathlib import Path
import torch
from facexlib.detection import init_detection_model

class Presence(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.net = init_detection_model("retinaface_mobile0.25", device="cpu", model_rootpath="build")
    def forward(self, bgr):
        return self.net(bgr - self.net.mean_tensor)[1][:, :, 1].amax(dim=1)

model = Presence().eval()
print(model.net.mean_tensor)
torch.onnx.export(model, torch.zeros(1,3,192,192), "filevoyager/retinaface-mobile.onnx",
                  input_names=["bgr"], output_names=["confidence"], opset_version=17, dynamo=False)
```

## Windows evaluation, 2026-12-22

Core i9-14900K, RTX 3090 installed. All application measurements used CPU inference. Keep concurrency at one until separately measured on hardware without a discrete GPU.

Two folders of 5,000 JPEGs each used copies of the 192-pixel [NASA astronaut image](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut) from scikit-image 0.24.0, also used in tests/fixtures/astronaut.png. Each mode started in a new process, then revisited both folders. Windows Shell caches were left intact. Each pass included 45 scroll and selection steps per folder and six rapid navigation requests 25 ms apart. Qt ran offscreen at 1140 × 760. Frame time covers scrolling, selection, repaint and event processing, excluding the 14 ms pacing delay. Navigation ends after loading and scroll restoration. The first cold visit includes window creation. CPU is process time as a percentage of one core. Peak working set is cumulative within each process.

| Detection | App cache | Navigation A/B ms | p95 selection ms | p95 frame ms | Initial viewport thumbnails/s | CPU | Peak MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | Cold | 1109 / 223 | 0.59 | 5.31 | 42.6 | 33% | 219 |
| On | Cold | 1089 / 204 | 0.60 | 4.95 | 43.5 | 42% | 246 |
| Off | Warm | 113 / 98 | 0.96 | 6.09 | All cached | 21% | 232 |
| On | Warm | 102 / 111 | 0.75 | 4.68 | All cached | 35% | 258 |

Cold throughput includes navigation through delivery of 98 initial thumbnails. Warm visits required zero new viewport requests. Detection cached 326 results during the first pass and reached 613 during the second. These single runs measure browsing under load with repeated content. Timing differences are subject to noise. They do not establish speedups or predict performance on varied originals.

### Quality and retained CUDA 13 comparison

The Windows Shell check used PNGs and H.264 MP4s containing black, one astronaut or a side-by-side pair. Both blank thumbnails were excluded and the four face thumbnails matched in all three views. A separate small benchmark resized the 200 grayscale 25-pixel scikit-image lfw_subset samples to 192 × 192 and ran three passes. Both CPU ONNX and CUDA RetinaFace matched 99 of 100 face samples and one of 100 background samples. These samples do not measure general accuracy on arbitrary videos, poses or small faces.

| Isolated detector | Samples/s | Process RSS increase | p95 / max 10 ms main-thread pulse |
| --- | ---: | ---: | ---: |
| ONNX Runtime 1.32 CPU | 616 | 45 MiB | 10.8 / 46.1 ms |
| PyTorch 2.12 CUDA 13, RTX 3090 | 84 | 1016 MiB | 11.3 / 50.8 ms |

The CUDA experiment ran the facexlib detector including box processing. It counted 0, 1, 1, 2, 2 and 2 faces on black, astronaut, face crop, horizontal and vertical paired crops and paired photos. Peak allocated CUDA tensors were 5.53 MiB, excluding driver and context costs. The CPU graph returns presence only. The timings compare these implementations including different postprocessing. CUDA and PyTorch are absent from the shipped detection path.
