"""Tests for image validation and MNIST-compatible 28x28 preprocessing."""

from __future__ import annotations

import base64
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from backend import preprocessing


def _img_to_data_uri(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _make_digit_image(kind: str = "seven", offset: tuple[int, int] = (0, 0)) -> str:
    img = Image.new("RGB", (280, 280), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    ox, oy = offset
    if kind == "seven":
        draw.line([(60 + ox, 60 + oy), (210 + ox, 60 + oy), (110 + ox, 225 + oy)], fill=(17, 24, 39), width=18)
    elif kind == "one":
        draw.line([(140 + ox, 45 + oy), (140 + ox, 235 + oy)], fill=(17, 24, 39), width=16)
    elif kind == "unusual_crossed_seven":
        draw.line([(55, 55), (200, 55), (95, 230)], fill=(17, 24, 39), width=16)
        draw.line([(85, 145), (175, 138)], fill=(17, 24, 39), width=14)
    elif kind == "zero":
        draw.ellipse([70 + ox, 55 + oy, 210 + ox, 225 + oy], outline=(17, 24, 39), width=18)
    return _img_to_data_uri(img)


def test_rejects_empty_canvas():
    blank = Image.new("RGB", (280, 280), (255, 255, 255))
    with pytest.raises(preprocessing.SampleValidationError) as exc:
        preprocessing.validate_and_preprocess(_img_to_data_uri(blank))
    assert exc.value.code == "EMPTY_SUBMISSION"


def test_rejects_tiny_dot():
    img = Image.new("RGB", (280, 280), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    # Draw a tiny 4x4 dot (more than 15 pixels? make a 5x5 block = 25px, still <6x6 -> TOO_SMALL or EMPTY)
    draw.rectangle([100, 100, 104, 104], fill=(0, 0, 0))
    with pytest.raises(preprocessing.SampleValidationError) as exc:
        preprocessing.validate_and_preprocess(_img_to_data_uri(img))
    assert exc.value.code in ("EMPTY_SUBMISSION", "TOO_SMALL")


def test_rejects_full_scribble():
    filled = Image.new("RGB", (280, 280), (255, 255, 255))
    draw = ImageDraw.Draw(filled)
    draw.rectangle([20, 20, 260, 260], fill=(10, 10, 10))
    with pytest.raises(preprocessing.SampleValidationError) as exc:
        preprocessing.validate_and_preprocess(_img_to_data_uri(filled))
    assert exc.value.code == "TOO_DENSE"


def test_valid_digit_produces_centered_28x28_white_on_black():
    # Draw off-center near top-left to verify center-of-mass centering
    payload = _make_digit_image("seven", offset=(-35, -35))
    res = preprocessing.validate_and_preprocess(payload)

    assert res.original_width == 280
    assert res.original_height == 280
    assert res.preprocessed_array.shape == (28, 28)
    assert res.preprocessed_array.dtype == np.uint8

    # Background corners must be black (0), ink peak must be white (255)
    assert res.preprocessed_array[0, 0] == 0
    assert res.preprocessed_array[27, 27] == 0
    assert res.preprocessed_array.max() == 255

    # Center of mass should be close to (13.5, 13.5)
    arr = res.preprocessed_array.astype(np.float32)
    ys, xs = np.indices(arr.shape)
    cy = float((ys * arr).sum() / arr.sum())
    cx = float((xs * arr).sum() / arr.sum())
    assert 10.5 <= cx <= 16.5
    assert 10.5 <= cy <= 16.5


def test_preserves_aspect_ratio_and_accepts_unusual_styles():
    # Thin vertical '1' should remain thin horizontally, not stretched to 20x20
    res_one = preprocessing.validate_and_preprocess(_make_digit_image("one"))
    active_cols = np.where(res_one.preprocessed_array.max(axis=0) > 20)[0]
    assert len(active_cols) <= 8

    # Crossed European-style '7' must be accepted without shape-classifier rejection
    res_crossed = preprocessing.validate_and_preprocess(_make_digit_image("unusual_crossed_seven"))
    assert res_crossed.preprocessed_array.shape == (28, 28)
