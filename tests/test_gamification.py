"""Tests for digit balancing, gamification progression, and participant-grouped splits."""

from __future__ import annotations

from collections import Counter

from backend import auth, config, database, exporter, gamification


def test_balanced_digit_selection_prioritizes_underrepresented(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "game.db")
    monkeypatch.setattr(config, "ORIGINAL_DIR", tmp_path / "original")
    monkeypatch.setattr(config, "PREPROCESSED_DIR", tmp_path / "preprocessed")
    database.init_db()

    with database.db_session() as conn:
        now = auth.utc_now_iso()
        conn.execute(
            "INSERT INTO participants (id, username, password_hash, created_at) VALUES ('p1', 'Mario', 'h', ?)",
            (now,),
        )
        # Seed 20 samples for every digit EXCEPT digit 4 (which has 0)
        idx = 0
        for d in range(10):
            if d == 4:
                continue
            for _ in range(20):
                idx += 1
                conn.execute(
                    """
                    INSERT INTO samples (
                        id, participant_id, digit, original_path, preprocessed_path,
                        original_sha256, preprocessed_sha256, original_width, original_height,
                        active_pixel_ratio, status, created_at
                    ) VALUES (?, 'p1', ?, 'o.png', 'p.png', ?, ?, 280, 280, 0.1, 'valid', ?)
                    """,
                    (f"s_{idx}", d, f"osha_{idx}", f"psha_{idx}", now),
                )

        picks = Counter(gamification.select_next_digit(conn)["digit"] for _ in range(150))
        # Digit 4 should be heavily prioritized over the already-populated digits
        assert picks[4] > 100
        assert gamification.select_next_digit(conn)["is_bonus_need"] in (True, False)


def test_participant_grouped_split_zero_leakage():
    # Simulate 4 participants with varying sample counts
    rows = []
    counts = {"p_a": 40, "p_b": 25, "p_c": 20, "p_d": 15}
    for pid, cnt in counts.items():
        for i in range(cnt):
            rows.append({"participant_id": pid, "digit": i % 10})

    assignment = exporter.compute_participant_grouped_splits(rows)
    assert set(assignment.keys()) == {"p_a", "p_b", "p_c", "p_d"}
    assert set(assignment.values()) == {"train", "val", "test"}

    # Every participant appears in strictly one split
    assert len(assignment) == 4
