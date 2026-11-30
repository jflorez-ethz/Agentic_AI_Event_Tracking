"""Pretrained person detector used to confirm R1 (optional). RF-DETR Nano (rfdetr, Apache-2.0, COCO-pretrained, no
fine-tuning), loaded on first use so that importing this module costs nothing. CPU in this project.

A detector is a callable: RGB image (H x W x 3 uint8) -> [(x0, y0, x1, y1, confidence, class name)] in image pixels.
"""
from __future__ import annotations

import time


class NanoDetector:
    name = "rfdetr_nano_384"

    def __init__(self, threshold: float = 0.1):
        self.threshold, self._model, self.ms = threshold, None, []

    def __call__(self, image):
        from PIL import Image
        if self._model is None:
            import rfdetr
            self._model = rfdetr.RFDETRNano()
        t = time.perf_counter()
        d = self._model.predict(Image.fromarray(image), threshold=self.threshold)
        self.ms.append((time.perf_counter() - t) * 1000)
        return [(float(b[0]), float(b[1]), float(b[2]), float(b[3]), float(c), str(k))
                for b, c, k in zip(d.xyxy, d.confidence, d.data["class_name"])]
