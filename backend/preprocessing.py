"""Handwritten digit image validation and MNIST-compatible 28x28 preprocessing."""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, UnidentifiedImageError

from backend import config

MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB safety limit


class SampleValidationError(Exception):
    """Raised when an uploaded handwritten sample fails technical quality checks."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ProcessedSample:
    """Result of validating and preprocessing a single handwritten digit image."""

    original_bytes: bytes
    preprocessed_bytes: bytes
    original_sha256: str
    preprocessed_sha256: str
    original_width: int
    original_height: int
    active_pixel_ratio: float
    preprocessed_array: np.ndarray  # shape (28, 28), uint8, white foreground on black bg


def decode_image_payload(image_data: str) -> bytes:
    """Decode a base64 or data-URI PNG/image string into raw bytes."""
    if not isinstance(image_data, str) or not image_data.strip():
        raise SampleValidationError("EMPTY_PAYLOAD", "No image data was received.")

    payload = image_data.strip()
    if payload.startswith("data:"):
        header, _, b64_part = payload.partition(",")
        if ";base64" not in header.lower() or not b64_part:
            raise SampleValidationError("INVALID_FORMAT", "Unsupported image data URL format.")
        payload = b64_part

    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SampleValidationError("INVALID_BASE64", "Image payload is not valid base64.") from exc

    if len(raw) == 0:
        raise SampleValidationError("EMPTY_PAYLOAD", "Image payload is empty.")
    if len(raw) > MAX_IMAGE_BYTES:
        raise SampleValidationError("IMAGE_TOO_LARGE", "Image exceeds maximum allowed size (2 MB).")
    return raw


def _to_white_on_black_grayscale(img: Image.Image) -> np.ndarray:
    """Convert any PIL image into grayscale uint8 with white ink on a black background."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        composited = Image.alpha_composite(white_bg, rgba)
        gray = composited.convert("L")
    else:
        gray = img.convert("L")

    arr = np.asarray(gray, dtype=np.uint8)

    # Detect background polarity from the 2px outer border so both black-on-white
    # canvas drawings and white-on-black inputs normalize cleanly.
    border_pixels = np.concatenate(
        [arr[:2, :].ravel(), arr[-2:, :].ravel(), arr[:, :2].ravel(), arr[:, -2:].ravel()]
    )
    if float(np.median(border_pixels)) > 127.0:
        arr = 255 - arr

    # Suppress very faint anti-aliasing background noise
    arr = np.where(arr < 15, 0, arr).astype(np.uint8)
    return arr


def _center_and_resize_28x28(fg: np.ndarray, ymin: int, xmin: int, ymax: int, xmax: int) -> np.ndarray:
    """Resize bounding box to fit in 20x20 preserving aspect ratio and center by mass in 28x28."""
    crop = fg[ymin : ymax + 1, xmin : xmax + 1]
    h, w = crop.shape
    scale = config.CANVAS_TARGET_BOX / float(max(h, w))
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))

    crop_img = Image.fromarray(crop, mode="L")
    resized_img = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    resized = np.asarray(resized_img, dtype=np.float32)

    # Compute center of mass of the resized digit
    total_mass = float(resized.sum())
    if total_mass > 0.0:
        ys, xs = np.indices(resized.shape, dtype=np.float32)
        cy = float((ys * resized).sum() / total_mass)
        cx = float((xs * resized).sum() / total_mass)
    else:
        cy = new_h / 2.0
        cx = new_w / 2.0

    target_center = (config.PREPROCESSED_SIZE - 1) / 2.0  # 13.5 for 28x28
    ox = int(round(target_center - cx))
    oy = int(round(target_center - cy))

    # Clamp placement strictly within bounds so no stroke pixels are cropped
    ox = max(0, min(config.PREPROCESSED_SIZE - new_w, ox))
    oy = max(0, min(config.PREPROCESSED_SIZE - new_h, oy))

    canvas28 = np.zeros((config.PREPROCESSED_SIZE, config.PREPROCESSED_SIZE), dtype=np.float32)
    canvas28[oy : oy + new_h, ox : ox + new_w] = resized

    max_val = float(canvas28.max())
    if max_val > 0.0:
        canvas28 = np.clip(canvas28 * (255.0 / max_val), 0.0, 255.0)

    return canvas28.astype(np.uint8)


def validate_and_preprocess(image_data: str) -> ProcessedSample:
    """Decode, quality-check, and preprocess a handwritten digit submission."""
    raw_bytes = decode_image_payload(image_data)

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            width, height = img.size
            if width < 28 or height < 28 or width > 2048 or height > 2048:
                raise SampleValidationError(
                    "INVALID_DIMENSIONS",
                    f"Image dimensions ({width}x{height}) are outside the allowed range.",
                )
            # Re-encode lossless PNG copy of original if needed, or preserve exact PNG bytes
            if img.format == "PNG":
                original_bytes = raw_bytes
            else:
                orig_buf = io.BytesIO()
                img.save(orig_buf, format="PNG")
                original_bytes = orig_buf.getvalue()

            fg = _to_white_on_black_grayscale(img)
    except SampleValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise SampleValidationError("CORRUPT_IMAGE", "Could not decode uploaded image file.") from exc

    active_mask = fg > 20
    active_count = int(active_mask.sum())
    active_ratio = active_count / float(fg.size)

    if active_count < 15 or active_ratio < 0.004:
        raise SampleValidationError(
            "EMPTY_SUBMISSION",
            "Oops! Your canvas looks empty or too faint. Draw the digit clearly before submitting!",
        )

    ys, xs = np.where(active_mask)
    ymin, ymax = int(ys.min()), int(ys.max())
    xmin, xmax = int(xs.min()), int(xs.max())
    bbox_w = xmax - xmin + 1
    bbox_h = ymax - ymin + 1

    if bbox_w < 6 and bbox_h < 6:
        raise SampleValidationError(
            "TOO_SMALL",
            "That looks like a tiny dot! Please draw a full digit inside the pad.",
        )

    if active_ratio > 0.65:
        raise SampleValidationError(
            "TOO_DENSE",
            "Too much of the pad is filled! Please clear and draw a single clean digit.",
        )

    arr28 = _center_and_resize_28x28(fg, ymin, xmin, ymax, xmax)
    out_buf = io.BytesIO()
    Image.fromarray(arr28, mode="L").save(out_buf, format="PNG")
    preprocessed_bytes = out_buf.getvalue()

    return ProcessedSample(
        original_bytes=original_bytes,
        preprocessed_bytes=preprocessed_bytes,
        original_sha256=hashlib.sha256(original_bytes).hexdigest(),
        preprocessed_sha256=hashlib.sha256(preprocessed_bytes).hexdigest(),
        original_width=width,
        original_height=height,
        active_pixel_ratio=round(active_ratio, 6),
        preprocessed_array=arr28,
    )
