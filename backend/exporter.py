"""Deep-learning dataset export (PNGs, metadata CSV/JSON, participant-grouped splits, NPZ, README)."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from backend import config, database
from backend.auth import utc_now_iso


def compute_participant_grouped_splits(rows: list[sqlite3.Row]) -> dict[str, str]:
    """Assign each participant_id to 'train', 'val', or 'test' with zero writer leakage."""
    by_participant: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        by_participant[str(row["participant_id"])].append(row)

    participants = sorted(
        by_participant.keys(),
        key=lambda pid: (-len(by_participant[pid]), pid),
    )
    n_p = len(participants)
    if n_p == 0:
        return {}
    if n_p == 1:
        return {participants[0]: "train"}
    if n_p == 2:
        return {participants[0]: "train", participants[1]: "test"}

    total_samples = len(rows)
    targets = {
        "train": 0.70 * total_samples,
        "val": 0.15 * total_samples,
        "test": 0.15 * total_samples,
    }
    split_counts = {"train": 0, "val": 0, "test": 0}
    split_digits: dict[str, set[int]] = {"train": set(), "val": set(), "test": set()}
    assignment: dict[str, str] = {}

    for idx, pid in enumerate(participants):
        p_rows = by_participant[pid]
        p_count = len(p_rows)
        p_digits = {int(r["digit"]) for r in p_rows}
        remaining_p = n_p - idx
        empty_splits = [s for s in ("train", "val", "test") if split_counts[s] == 0]

        if len(empty_splits) >= remaining_p:
            candidate_splits = empty_splits
        else:
            candidate_splits = ["train", "val", "test"]

        def _score(split_name: str) -> tuple[float, int, int]:
            deficit = targets[split_name] - split_counts[split_name]
            new_digit_coverage = len(p_digits - split_digits[split_name])
            order_tie = {"train": 2, "val": 1, "test": 0}[split_name]
            return (deficit, new_digit_coverage, order_tie)

        chosen = max(candidate_splits, key=_score)
        assignment[pid] = chosen
        split_counts[chosen] += p_count
        split_digits[chosen].update(p_digits)

    return assignment


def _build_dataset_readme(
    total_samples: int,
    num_participants: int,
    split_counts: dict[str, int],
    digit_counts: dict[int, int],
    exported_at: str,
) -> str:
    """Generate comprehensive README_DATASET.md for PyTorch and TensorFlow/Keras users."""
    dist_lines = "\n".join(f"- Digit `{d}`: {digit_counts[d]} samples" for d in range(10))
    return f"""# Super Mario Digit Quest — Handwritten Digit Dataset

Exported at: `{exported_at}`  
Total valid samples: **{total_samples}**  
Unique contributors: **{num_participants}**  

## 1. Image Specifications & Preprocessing

- **Original Images** (`original_images/<digit>/<sample_id>.png`):  
  Raw lossless PNG captures straight from the player's handwriting canvas. Preserved untouched so custom preprocessing pipelines can be applied later.
- **Preprocessed Images** (`preprocessed_28x28/<digit>/<sample_id>.png`):  
  MNIST-compatible **28x28** single-channel grayscale (`L`) PNGs:
  - Orientation: **White digit foreground (255)** on **black background (0)** (standard MNIST convention).
  - Bounding-box crop & aspect-preserving Lanczos resize into a **20x20** box.
  - Centered by **center of mass** inside the **28x28** frame without stroke clipping.
  - Linear contrast normalization to `[0, 255]` (`uint8` in PNGs, `float32` normalized to `[0.0, 1.0]` in `dataset_numpy.npz`).

## 2. Dataset Split Strategy (Zero Writer Leakage)

- Split counts: `train` = {split_counts.get('train', 0)}, `val` = {split_counts.get('val', 0)}, `test` = {split_counts.get('test', 0)}
- **Participant-grouped splitting**: All samples written by a given `participant_id` are placed in the **same** split (`train`, `val`, or `test`). This prevents writer-related data leakage and gives realistic evaluation on unseen handwriting styles.

## 3. Digit Distribution (0–9)

{dist_lines}

## 4. Archive Contents

- `original_images/<0-9>/<sample_id>.png`
- `preprocessed_28x28/<0-9>/<sample_id>.png`
- `metadata.csv` and `metadata.json`
- `splits.json`
- `dataset_numpy.npz` (`X_train`, `y_train`, `X_val`, `y_val`, `X_test`, `y_test`, `X_all`, `y_all`, `X_all_uint8`, `splits_all`, `participant_ids_all`, `sample_ids_all`)

## 5. Quick Start: PyTorch

```python
import numpy as np
import torch
from torch.utils.data import TensorDataset, DataLoader

data = np.load("dataset_numpy.npz")
X_train = torch.from_numpy(data["X_train"]).unsqueeze(1)  # (N, 1, 28, 28), float32 [0, 1]
y_train = torch.from_numpy(data["y_train"]).long()

train_loader = DataLoader(TensorDataset(X_train, y_train), batch_size=32, shuffle=True)
```

## 6. Quick Start: TensorFlow / Keras

```python
import numpy as np
import tensorflow as tf

data = np.load("dataset_numpy.npz")
X_train = data["X_train"][..., np.newaxis]  # (N, 28, 28, 1), float32 [0, 1]
y_train = data["y_train"]

ds_train = tf.data.Dataset.from_tensor_slices((X_train, y_train)).shuffle(1024).batch(32)
```
"""


def build_dataset_zip(conn: sqlite3.Connection) -> bytes:
    """Build an in-memory ZIP archive containing the complete deep-learning dataset."""
    rows = conn.execute(
        """
        SELECT
            s.id,
            s.participant_id,
            p.username,
            s.digit,
            s.original_path,
            s.preprocessed_path,
            s.original_blob,
            s.preprocessed_blob,
            s.original_sha256,
            s.preprocessed_sha256,
            s.original_width,
            s.original_height,
            s.active_pixel_ratio,
            s.stroke_count,
            s.draw_duration_ms,
            s.created_at
        FROM samples s
        JOIN participants p ON p.id = s.participant_id
        WHERE s.status = 'valid'
        ORDER BY s.created_at ASC, s.id ASC
        """
    ).fetchall()

    participant_splits = compute_participant_grouped_splits(rows)
    exported_at = utc_now_iso()

    metadata_records: list[dict[str, Any]] = []
    splits_manifest: dict[str, list[str]] = {"train": [], "val": [], "test": []}
    split_counts = {"train": 0, "val": 0, "test": 0}
    digit_counts = {d: 0 for d in range(10)}

    arrs_by_split: dict[str, list[np.ndarray]] = {"train": [], "val": [], "test": []}
    labels_by_split: dict[str, list[int]] = {"train": [], "val": [], "test": []}
    all_uint8: list[np.ndarray] = []
    all_labels: list[int] = []
    all_splits: list[str] = []
    all_pids: list[str] = []
    all_sids: list[str] = []

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for row in rows:
            sid = str(row["id"])
            pid = str(row["participant_id"])
            digit = int(row["digit"])
            split_name = participant_splits.get(pid, "train")

            orig_bytes = database.load_sample_bytes(row, "original")
            prep_bytes = database.load_sample_bytes(row, "preprocessed")
            if orig_bytes is None or prep_bytes is None:
                continue

            orig_zip_path = f"original_images/{digit}/{sid}.png"
            prep_zip_path = f"preprocessed_28x28/{digit}/{sid}.png"

            zf.writestr(orig_zip_path, orig_bytes)
            zf.writestr(prep_zip_path, prep_bytes)

            with Image.open(io.BytesIO(prep_bytes)) as pimg:
                arr28 = np.asarray(pimg.convert("L"), dtype=np.uint8)

            arr_float = (arr28.astype(np.float32) / 255.0)
            arrs_by_split[split_name].append(arr_float)
            labels_by_split[split_name].append(digit)
            all_uint8.append(arr28)
            all_labels.append(digit)
            all_splits.append(split_name)
            all_pids.append(pid)
            all_sids.append(sid)

            splits_manifest[split_name].append(sid)
            split_counts[split_name] += 1
            digit_counts[digit] += 1

            metadata_records.append(
                {
                    "sample_id": sid,
                    "participant_id": pid,
                    "username": str(row["username"]),
                    "digit": digit,
                    "split": split_name,
                    "created_at": str(row["created_at"]),
                    "original_image": orig_zip_path,
                    "preprocessed_image": prep_zip_path,
                    "original_sha256": str(row["original_sha256"]),
                    "preprocessed_sha256": str(row["preprocessed_sha256"]),
                    "original_width": int(row["original_width"]),
                    "original_height": int(row["original_height"]),
                    "active_pixel_ratio": float(row["active_pixel_ratio"]),
                    "stroke_count": int(row["stroke_count"]),
                    "draw_duration_ms": int(row["draw_duration_ms"]),
                }
            )

        # metadata.csv
        csv_buf = io.StringIO()
        fieldnames = [
            "sample_id",
            "participant_id",
            "username",
            "digit",
            "split",
            "created_at",
            "original_image",
            "preprocessed_image",
            "original_sha256",
            "preprocessed_sha256",
            "original_width",
            "original_height",
            "active_pixel_ratio",
            "stroke_count",
            "draw_duration_ms",
        ]
        writer = csv.DictWriter(csv_buf, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(metadata_records)
        zf.writestr("metadata.csv", csv_buf.getvalue().encode("utf-8"))

        # metadata.json
        zf.writestr(
            "metadata.json",
            json.dumps(
                {
                    "exported_at": exported_at,
                    "total_samples": len(metadata_records),
                    "image_dimensions": {"width": 28, "height": 28, "channels": 1},
                    "preprocessing": {
                        "color_space": "grayscale",
                        "orientation": "white_foreground_on_black_background",
                        "normalization": "float32 [0.0, 1.0] in npz; uint8 [0, 255] in PNGs",
                        "centering": "aspect_preserving_20px_box_center_of_mass_28x28",
                    },
                    "split_counts": split_counts,
                    "digit_counts": {str(d): digit_counts[d] for d in range(10)},
                    "samples": metadata_records,
                },
                indent=2,
            ).encode("utf-8"),
        )

        # splits.json
        zf.writestr(
            "splits.json",
            json.dumps(
                {
                    "strategy": "participant_grouped",
                    "zero_writer_leakage": True,
                    "participant_splits": participant_splits,
                    "split_counts": split_counts,
                    "sample_ids": splits_manifest,
                },
                indent=2,
            ).encode("utf-8"),
        )

        # dataset_numpy.npz
        def _stack_x(items: list[np.ndarray]) -> np.ndarray:
            if not items:
                return np.empty((0, 28, 28), dtype=np.float32)
            return np.stack(items, axis=0).astype(np.float32)

        def _stack_y(items: list[int]) -> np.ndarray:
            return np.array(items, dtype=np.int64)

        npz_buf = io.BytesIO()
        np.savez_compressed(
            npz_buf,
            X_train=_stack_x(arrs_by_split["train"]),
            y_train=_stack_y(labels_by_split["train"]),
            X_val=_stack_x(arrs_by_split["val"]),
            y_val=_stack_y(labels_by_split["val"]),
            X_test=_stack_x(arrs_by_split["test"]),
            y_test=_stack_y(labels_by_split["test"]),
            X_all=_stack_x(
                [a.astype(np.float32) / 255.0 for a in all_uint8]
            ),
            y_all=_stack_y(all_labels),
            X_all_uint8=(
                np.stack(all_uint8, axis=0).astype(np.uint8)
                if all_uint8
                else np.empty((0, 28, 28), dtype=np.uint8)
            ),
            splits_all=np.array(all_splits),
            participant_ids_all=np.array(all_pids),
            sample_ids_all=np.array(all_sids),
        )
        zf.writestr("dataset_numpy.npz", npz_buf.getvalue())

        # README_DATASET.md
        readme_text = _build_dataset_readme(
            total_samples=len(metadata_records),
            num_participants=len(participant_splits),
            split_counts=split_counts,
            digit_counts=digit_counts,
            exported_at=exported_at,
        )
        zf.writestr("README_DATASET.md", readme_text.encode("utf-8"))

    return zip_buf.getvalue()
