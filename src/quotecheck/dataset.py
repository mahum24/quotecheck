"""Load the public RFQ engineering-drawing dataset.

Source: https://huggingface.co/datasets/ecado/rfq-engineering-drawings
600 RFQ drawings (480 train / 60 validation / 60 test) as PNG images, each with
a structured ground-truth parse of its title block, dimensions, GD&T callouts,
surface finish, treatment and notes.
"""
from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import pandas as pd
from PIL import Image

HF_BASE = "https://huggingface.co/datasets/ecado/rfq-engineering-drawings/resolve/main/data"
SPLITS = {"train": "train-00000-of-00001.parquet", "validation": "validation-00000-of-00001.parquet", "test": "test-00000-of-00001.parquet"}


@dataclass
class Record:
    drawing_id: str
    image: Image.Image
    truth: dict


def download(raw_dir: Path) -> None:
    """Fetch the three parquet splits if they are not already on disk."""
    import urllib.request

    raw_dir.mkdir(parents=True, exist_ok=True)
    for split, name in SPLITS.items():
        target = raw_dir / f"{split}.parquet"
        if target.exists():
            continue
        urllib.request.urlretrieve(f"{HF_BASE}/{name}", target)


def load(raw_dir: Path, split: str, limit: int | None = None) -> Iterator[Record]:
    df = pd.read_parquet(raw_dir / f"{split}.parquet")
    if limit is not None:
        df = df.head(limit)
    for _, row in df.iterrows():
        truth = json.loads(row["ground_truth"])["gt_parse"]
        image = Image.open(io.BytesIO(row["image"]["bytes"])).convert("RGB")
        drawing_id = Path(row["image"]["path"]).stem
        yield Record(drawing_id=drawing_id, image=image, truth=truth)
