"""Read a drawing image into located text items.

Two passes, because an engineering sheet carries two kinds of text that fail in
different ways:

* the sheet pass reads the title block, notes and symbol labels, which are black
  on white and easy;
* the dimension pass isolates the blue annotation layer first. Dimension text is
  drawn across the part outline, so reading the page as one image loses
  callouts. Separating the colour the dimensions are drawn in removes the
  geometry behind them.

The dimension pass is run at three magnifications. Thin glyphs such as the
decimal point survive at some scales and not others, so the readings are
reconciled by position: a value that every scale agrees on is trusted, and a
value they disagree on is reported with lower confidence instead of being
guessed. That confidence is what later decides whether a quotation can go out
automatically.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

_ENGINE = None


def engine():
    global _ENGINE
    if _ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _ENGINE = RapidOCR()
    return _ENGINE


@dataclass
class TextItem:
    text: str
    score: float
    x: float
    y: float
    w: float
    h: float
    source: str

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


def _run(image: Image.Image, source: str, scale: float = 1.0) -> list[TextItem]:
    arr = np.asarray(image.convert("RGB"))
    result, _ = engine()(arr)
    items: list[TextItem] = []
    for box, text, score in result or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append(
            TextItem(
                text=text.strip(),
                score=float(score),
                x=min(xs) / scale,
                y=min(ys) / scale,
                w=(max(xs) - min(xs)) / scale,
                h=(max(ys) - min(ys)) / scale,
                source=source,
            )
        )
    return items


def blue_layer(image: Image.Image) -> Image.Image:
    """Keep only the blue annotation layer, as dark ink on white."""
    a = np.asarray(image.convert("RGB")).astype(np.int16)
    blueness = np.clip(a[..., 2] - np.maximum(a[..., 0], a[..., 1]), 0, 255)
    peak = int(blueness.max()) or 1
    ink = (blueness.astype(float) / peak * 255.0).clip(0, 255)
    return Image.fromarray((255 - ink).astype(np.uint8)).convert("RGB")


def read_dimensions(image: Image.Image, scales: tuple[int, ...] = (2, 3, 4)) -> list[TextItem]:
    """Read the blue annotation layer at several magnifications.

    Every reading is returned with its position normalised back to the original
    page, so the parser can pool readings of the same callout and see whether the
    magnifications agree.
    """
    layer = blue_layer(image)
    items: list[TextItem] = []
    for s in scales:
        big = layer.resize((layer.width * s, layer.height * s), Image.LANCZOS)
        items.extend(_run(big, "dimension", scale=s))
    return items


def read(image: Image.Image) -> list[TextItem]:
    return _run(image, "sheet") + read_dimensions(image)
