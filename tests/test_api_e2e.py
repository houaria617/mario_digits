"""End-to-end API workflow tests: auth, submission, dashboard, leaderboard, admin, export."""

from __future__ import annotations

import base64
import io
import zipfile

import numpy as np
import pytest
from PIL import Image, ImageDraw
from starlette.testclient import TestClient

from backend import app as app_module
from backend import config, database


def _draw_sample(digit: int, variant: int = 0) -> str:
    """Render distinct synthetic handwritten digit PNGs for testing."""
    img = Image.new("RGB", (280, 280), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    shift = variant * 4
    if digit == 0:
        draw.ellipse([70 + shift, 55 + shift, 210, 225], outline=(15, 23, 42), width=16)
    elif digit == 1:
        draw.line([(135 + shift, 45), (135 + shift, 235)], fill=(15, 23, 42), width=16)
    elif digit == 7:
        draw.line([(60 + shift, 60), (210, 60 + shift), (110, 230)], fill=(15, 23, 42), width=16)
    else:
        draw.rectangle([75 + shift, 60 + digit * 2, 195, 215], outline=(15, 23, 42), width=15)
        draw.line([(75, 130 + digit * 3 + shift), (195, 130 + shift)], fill=(15, 23, 42), width=14)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "game.db")
    monkeypatch.setattr(config, "ORIGINAL_DIR", tmp_path / "original")
    monkeypatch.setattr(config, "PREPROCESSED_DIR", tmp_path / "preprocessed")
    monkeypatch.setattr(config, "ADMIN_PASSCODE", "secret-castle-key")
    database.init_db()
    test_app = app_module.create_app()
    with TestClient(test_app) as c:
        yield c


def test_vercel_entrypoint_and_sql_translator():
    import json
    from pathlib import Path
    from api.index import app as vercel_app

    assert vercel_app is not None
    vercel_cfg = json.loads((Path(__file__).resolve().parent.parent / "vercel.json").read_text())
    assert vercel_cfg["rewrites"][0]["destination"] == "/api/index"

    assert (
        database._translate_qmark_to_pyformat("SELECT * FROM t WHERE a = ? AND b = 'what?'")
        == "SELECT * FROM t WHERE a = %s AND b = 'what?'"
    )


def test_static_frontend_assets_served(client: TestClient):
    for path in (
        "/",
        "/css/style.css",
        "/js/audio.js",
        "/js/sprites.js",
        "/js/api.js",
        "/js/canvas.js",
        "/js/app.js",
        "/api/health",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"


def test_full_end_to_end_workflow(client: TestClient):
    # 1. Public stats work before any players exist
    pub = client.get("/api/stats/public")
    assert pub.status_code == 200
    assert pub.json()["dataset_stats"]["total_valid_samples"] == 0

    # 2. Instant passwordless start for 3 players (Mario, Luigi, and auto-named Toad/Hero)
    r1 = client.post("/api/player/start", json={"username": "MarioHero", "avatar": "mario"})
    assert r1.status_code == 201
    mario_token = r1.json()["token"]

    # Duplicate explicit username rejected
    dup_reg = client.post("/api/player/start", json={"username": "mariohero"})
    assert dup_reg.status_code == 409

    # Zero-input instant guest start auto-generates a hero name and avatar
    r2 = client.post("/api/player/start", json={})
    assert r2.status_code == 201
    luigi_token = r2.json()["token"]
    assert r2.json()["player"]["username"]

    # Passwordless profile update sets custom nickname
    luigi_hdr = {"Authorization": f"Bearer {luigi_token}"}
    upd = client.patch("/api/player/profile", headers=luigi_hdr, json={"username": "LuigiHero", "avatar": "luigi"})
    assert upd.status_code == 200
    assert upd.json()["player"]["username"] == "LuigiHero"

    r3 = client.post("/api/player/start", json={"username": "ToadHero", "avatar": "toad"})
    assert r3.status_code == 201
    toad_token = r3.json()["token"]

    mario_hdr = {"Authorization": f"Bearer {mario_token}"}
    toad_hdr = {"Authorization": f"Bearer {toad_token}"}

    # 3. Verify next-digit returns valid 0..9
    nxt = client.get("/api/game/next-digit", headers=mario_hdr)
    assert nxt.status_code == 200
    assert 0 <= nxt.json()["digit"] <= 9

    # 4. Reject non-digit label & blank image without increasing score
    bad_label = client.post(
        "/api/samples",
        headers=mario_hdr,
        json={"digit": "A", "image_data": _draw_sample(0)},
    )
    assert bad_label.status_code == 400

    blank_img = Image.new("RGB", (280, 280), (255, 255, 255))
    buf = io.BytesIO()
    blank_img.save(buf, format="PNG")
    blank_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    bad_blank = client.post(
        "/api/samples",
        headers=mario_hdr,
        json={"digit": 5, "image_data": blank_b64},
    )
    assert bad_blank.status_code == 400
    assert client.get("/api/auth/me", headers=mario_hdr).json()["player"]["score"] == 0

    # 5. Mario submits all 10 digits (0..9) -> triggers First Jump + Rainbow Run + First Coin + 10-Up + Full Spectrum + Level 2!
    first_sample_payload = _draw_sample(0, variant=0)
    first_sample_id = None
    for d in range(10):
        payload = first_sample_payload if d == 0 else _draw_sample(d, variant=d)
        resp = client.post(
            "/api/samples",
            headers=mario_hdr,
            json={"digit": d, "image_data": payload, "stroke_count": 2, "draw_duration_ms": 900},
        )
        assert resp.status_code == 201
        if d == 0:
            first_sample_id = resp.json()["sample"]["id"]

    # Duplicate exact image by Mario rejected (409)
    dup_sub = client.post(
        "/api/samples",
        headers=mario_hdr,
        json={"digit": 0, "image_data": first_sample_payload},
    )
    assert dup_sub.status_code == 409

    # Verify Mario dashboard reflects all 10 digits, challenges, achievements, and image serving
    dash = client.get("/api/player/dashboard", headers=mario_hdr).json()
    assert dash["player"]["valid_samples"] == 10
    assert dash["player"]["level_info"]["level"] == 2
    assert all(dash["digit_counts"][str(d)] == 1 for d in range(10))
    completed_ids = {c["id"] for c in dash["challenges"] if c["completed"]}
    assert "first_jump" in completed_ids
    assert "rainbow_run" in completed_ids
    unlocked_ids = {a["id"] for a in dash["achievements"] if a["unlocked"]}
    assert {"first_coin", "ten_up", "full_spectrum"}.issubset(unlocked_ids)

    img_orig = client.get(f"/api/samples/{first_sample_id}/image/original")
    img_prep = client.get(f"/api/samples/{first_sample_id}/image/preprocessed")
    assert img_orig.status_code == 200
    assert img_prep.status_code == 200
    with Image.open(io.BytesIO(img_prep.content)) as pimg:
        assert pimg.size == (28, 28)
        assert pimg.mode == "L"

    # 6. Luigi and Toad submit samples so we have 3 distinct writers for grouped export splits
    for v in range(3):
        assert client.post(
            "/api/samples",
            headers=luigi_hdr,
            json={"digit": v, "image_data": _draw_sample(v, variant=v + 1)},
        ).status_code == 201
        assert client.post(
            "/api/samples",
            headers=toad_hdr,
            json={"digit": v + 3, "image_data": _draw_sample(v + 3, variant=v + 2)},
        ).status_code == 201

    # 7. Leaderboard checks
    lb = client.get("/api/leaderboard", headers=luigi_hdr).json()
    assert lb["total_players"] == 3
    assert lb["entries"][0]["username"] == "MarioHero"
    assert lb["current_player"]["username"] == "LuigiHero"
    assert lb["current_player"]["is_current_player"] is True

    # 8. Admin login, inspect, remove & restore, and export ZIP
    assert client.post("/api/admin/login", json={"passcode": "wrong"}).status_code == 401
    adm = client.post("/api/admin/login", json={"passcode": "secret-castle-key"})
    assert adm.status_code == 200
    adm_hdr = {"X-Admin-Token": adm.json()["admin_token"]}

    ov = client.get("/api/admin/overview", headers=adm_hdr).json()
    assert ov["dataset_stats"]["total_valid_samples"] == 16

    # Remove Mario's first sample and check score & valid count decrease
    mario_score_before = dash["player"]["score"]
    rem = client.post(
        f"/api/admin/samples/{first_sample_id}/remove",
        headers=adm_hdr,
        json={"reason": "Test quality check"},
    )
    assert rem.status_code == 200
    mario_after_rem = client.get("/api/auth/me", headers=mario_hdr).json()["player"]
    assert mario_after_rem["valid_samples"] == 9
    assert mario_after_rem["score"] < mario_score_before

    # Restore sample
    res_resp = client.post(f"/api/admin/samples/{first_sample_id}/restore", headers=adm_hdr)
    assert res_resp.status_code == 200
    mario_after_res = client.get("/api/auth/me", headers=mario_hdr).json()["player"]
    assert mario_after_res["valid_samples"] == 10
    assert mario_after_res["score"] == mario_score_before

    # 9. Export Deep Learning ZIP bundle and validate contents
    exp = client.get("/api/admin/export", headers=adm_hdr)
    assert exp.status_code == 200
    assert "application/zip" in exp.headers["content-type"]

    with zipfile.ZipFile(io.BytesIO(exp.content)) as zf:
        names = set(zf.namelist())
        assert "metadata.csv" in names
        assert "metadata.json" in names
        assert "splits.json" in names
        assert "dataset_numpy.npz" in names
        assert "README_DATASET.md" in names

        import json
        splits_info = json.loads(zf.read("splits.json"))
        assert splits_info["zero_writer_leakage"] is True
        assert set(splits_info["participant_splits"].values()) == {"train", "val", "test"}

        # Verify participant-grouped splits have zero sample overlap
        s_train = set(splits_info["sample_ids"]["train"])
        s_val = set(splits_info["sample_ids"]["val"])
        s_test = set(splits_info["sample_ids"]["test"])
        assert len(s_train & s_val) == 0
        assert len(s_train & s_test) == 0
        assert len(s_val & s_test) == 0
        assert len(s_train) + len(s_val) + len(s_test) == 16

        npz = np.load(io.BytesIO(zf.read("dataset_numpy.npz")))
        assert npz["X_all"].shape == (16, 28, 28)
        assert npz["X_all"].dtype == np.float32
        assert 0.0 <= float(npz["X_all"].min()) <= float(npz["X_all"].max()) <= 1.0
        assert npz["y_all"].shape == (16,)
        assert npz["X_train"].shape[0] == len(s_train)
        assert npz["X_val"].shape[0] == len(s_val)
        assert npz["X_test"].shape[0] == len(s_test)
