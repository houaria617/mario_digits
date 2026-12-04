"""Gamification engine: balanced digit selection, scoring, levels, challenges, achievements."""

from __future__ import annotations

import math
import random
import sqlite3
from typing import Any, Optional

from backend import config
from backend.auth import utc_now_iso


def get_global_digit_counts(conn: sqlite3.Connection) -> dict[int, int]:
    """Return valid sample counts for each digit 0..9 across the entire dataset."""
    counts = {d: 0 for d in config.DIGITS}
    rows = conn.execute(
        """
        SELECT digit, COUNT(*) AS cnt
        FROM samples
        WHERE status = 'valid'
        GROUP BY digit
        """
    ).fetchall()
    for row in rows:
        counts[int(row["digit"])] = int(row["cnt"])
    return counts


def get_player_digit_counts(conn: sqlite3.Connection, participant_id: str) -> dict[int, int]:
    """Return valid sample counts for each digit 0..9 for a specific participant."""
    counts = {d: 0 for d in config.DIGITS}
    rows = conn.execute(
        """
        SELECT digit, COUNT(*) AS cnt
        FROM samples
        WHERE participant_id = ? AND status = 'valid'
        GROUP BY digit
        """,
        (participant_id,),
    ).fetchall()
    for row in rows:
        counts[int(row["digit"])] = int(row["cnt"])
    return counts


def is_digit_bonus_need(digit: int, global_counts: dict[int, int]) -> bool:
    """Return True when the digit is underrepresented compared to the global distribution."""
    values = list(global_counts.values())
    total = sum(values)
    if total == 0:
        return False
    min_c = min(values)
    max_c = max(values)
    avg_c = total / float(len(config.DIGITS))
    if max_c == min_c:
        return False
    return global_counts[digit] < avg_c or global_counts[digit] == min_c


def select_next_digit(
    conn: sqlite3.Connection,
    exclude_digit: Optional[int] = None,
) -> dict[str, Any]:
    """Select the next target digit (0-9) randomly while prioritizing underrepresented digits."""
    counts = get_global_digit_counts(conn)
    max_c = max(counts.values())
    min_c = min(counts.values())

    weights: list[float] = []
    for d in config.DIGITS:
        deficit = max_c - counts[d]
        w = float((deficit + 1) ** 2)
        if exclude_digit is not None and d == exclude_digit and (max_c - min_c) <= 2:
            w *= 0.45
        weights.append(w)

    chosen = random.choices(config.DIGITS, weights=weights, k=1)[0]
    bonus = is_digit_bonus_need(chosen, counts)
    return {
        "digit": chosen,
        "is_bonus_need": bonus,
        "global_digit_count": counts[chosen],
        "global_min_count": min_c,
        "global_max_count": max_c,
    }


def compute_level_info(valid_samples: int) -> dict[str, Any]:
    """Compute current Mario World level, rank, and progress to the next level."""
    current = config.LEVELS[0]
    next_level = None
    for idx, lvl in enumerate(config.LEVELS):
        if valid_samples >= lvl["min_samples"]:
            current = lvl
            next_level = config.LEVELS[idx + 1] if idx + 1 < len(config.LEVELS) else None

    if next_level is None:
        progress_pct = 100
        samples_to_next = 0
    else:
        span = next_level["min_samples"] - current["min_samples"]
        done = valid_samples - current["min_samples"]
        progress_pct = min(100, max(0, int(round((done / float(span)) * 100))))
        samples_to_next = max(0, next_level["min_samples"] - valid_samples)

    return {
        "level": current["level"],
        "world": current["world"],
        "world_name": current["name"],
        "rank": current["rank"],
        "next_level": next_level["level"] if next_level else None,
        "next_world": next_level["world"] if next_level else None,
        "next_min_samples": next_level["min_samples"] if next_level else None,
        "samples_to_next": samples_to_next,
        "progress_pct": progress_pct,
    }


def calculate_submission_reward(new_streak: int, is_bonus_need: bool) -> dict[str, int]:
    """Calculate score and coin rewards for a valid digit submission."""
    base_points = 100
    streak_bonus = min(max(0, new_streak - 1), 4) * 25
    need_bonus = 50 if is_bonus_need else 0
    coins = 1 + (1 if is_bonus_need else 0)
    return {
        "base_points": base_points,
        "streak_bonus": streak_bonus,
        "need_bonus": need_bonus,
        "total_points": base_points + streak_bonus + need_bonus,
        "coins": coins,
    }


def _challenge_progress(
    ch: dict[str, Any],
    total_valid: int,
    digit_counts: dict[int, int],
    bonus_digits_count: int,
) -> tuple[int, int]:
    """Return (current_progress, target) for a challenge definition."""
    ctype = ch["type"]
    target = int(ch["target"])
    if ctype == "total_samples":
        return min(total_valid, target), target
    if ctype == "distinct_digits":
        distinct = sum(1 for d in config.DIGITS if digit_counts[d] > 0)
        return min(distinct, target), target
    if ctype == "specific_digit":
        d = int(ch["digit"])
        return min(digit_counts[d], target), target
    if ctype == "bonus_digits":
        return min(bonus_digits_count, target), target
    if ctype == "min_per_digit":
        # Show number of digits that have reached the per-digit threshold (out of 10)
        met = sum(1 for d in config.DIGITS if digit_counts[d] >= target)
        return met, 10
    return 0, target


def evaluate_progression(
    conn: sqlite3.Connection,
    participant_id: str,
) -> dict[str, Any]:
    """Evaluate challenges & achievements for a participant and award newly earned bonuses."""
    participant = conn.execute(
        "SELECT id, score, coins, streak, best_streak, bonus_digits_count FROM participants WHERE id = ?",
        (participant_id,),
    ).fetchone()
    if participant is None:
        return {"new_challenges": [], "new_achievements": []}

    digit_counts = get_player_digit_counts(conn, participant_id)
    total_valid = sum(digit_counts.values())
    distinct_digits = sum(1 for d in config.DIGITS if digit_counts[d] > 0)
    max_single_digit = max(digit_counts.values())
    bonus_digits_count = int(participant["bonus_digits_count"])
    best_streak = int(participant["best_streak"])

    existing_ch = {
        r["challenge_id"]
        for r in conn.execute(
            "SELECT challenge_id FROM player_challenges WHERE participant_id = ?",
            (participant_id,),
        ).fetchall()
    }
    existing_ach = {
        r["achievement_id"]
        for r in conn.execute(
            "SELECT achievement_id FROM player_achievements WHERE participant_id = ?",
            (participant_id,),
        ).fetchall()
    }

    now = utc_now_iso()
    new_challenges: list[dict[str, Any]] = []
    bonus_score_earned = 0
    bonus_coins_earned = 0

    for ch in config.CHALLENGES:
        if ch["id"] in existing_ch:
            continue
        cur, tgt = _challenge_progress(ch, total_valid, digit_counts, bonus_digits_count)
        if cur >= tgt:
            conn.execute(
                """
                INSERT INTO player_challenges (participant_id, challenge_id, completed_at)
                VALUES (?, ?, ?)
                """,
                (participant_id, ch["id"], now),
            )
            bonus_score_earned += int(ch["reward_score"])
            bonus_coins_earned += int(ch["reward_coins"])
            new_challenges.append(
                {
                    "id": ch["id"],
                    "title": ch["title"],
                    "description": ch["description"],
                    "reward_score": ch["reward_score"],
                    "reward_coins": ch["reward_coins"],
                    "icon": ch["icon"],
                }
            )

    if bonus_score_earned > 0 or bonus_coins_earned > 0:
        conn.execute(
            """
            UPDATE participants
            SET score = score + ?, coins = coins + ?
            WHERE id = ?
            """,
            (bonus_score_earned, bonus_coins_earned, participant_id),
        )

    achievement_conditions = {
        "first_coin": total_valid >= 1,
        "ten_up": total_valid >= 10,
        "full_spectrum": distinct_digits >= 10,
        "fire_streak": best_streak >= 10,
        "star_power": best_streak >= 25,
        "balance_guardian": bonus_digits_count >= 5,
        "half_century": total_valid >= 50,
        "castle_conqueror": total_valid >= 100,
        "digit_specialist": max_single_digit >= 20,
    }

    new_achievements: list[dict[str, Any]] = []
    for ach in config.ACHIEVEMENTS:
        if ach["id"] in existing_ach:
            continue
        if achievement_conditions.get(ach["id"], False):
            conn.execute(
                """
                INSERT INTO player_achievements (participant_id, achievement_id, unlocked_at)
                VALUES (?, ?, ?)
                """,
                (participant_id, ach["id"], now),
            )
            new_achievements.append(ach)

    return {
        "new_challenges": new_challenges,
        "new_achievements": new_achievements,
        "bonus_score_earned": bonus_score_earned,
        "bonus_coins_earned": bonus_coins_earned,
    }


def get_player_challenges_view(conn: sqlite3.Connection, participant_id: str) -> list[dict[str, Any]]:
    """Return full list of challenges with live progress and completion status."""
    digit_counts = get_player_digit_counts(conn, participant_id)
    total_valid = sum(digit_counts.values())
    row = conn.execute(
        "SELECT bonus_digits_count FROM participants WHERE id = ?",
        (participant_id,),
    ).fetchone()
    bonus_digits_count = int(row["bonus_digits_count"]) if row else 0

    completed_rows = {
        r["challenge_id"]: r["completed_at"]
        for r in conn.execute(
            "SELECT challenge_id, completed_at FROM player_challenges WHERE participant_id = ?",
            (participant_id,),
        ).fetchall()
    }

    items: list[dict[str, Any]] = []
    for ch in config.CHALLENGES:
        cur, tgt = _challenge_progress(ch, total_valid, digit_counts, bonus_digits_count)
        completed_at = completed_rows.get(ch["id"])
        is_completed = completed_at is not None
        pct = 100 if is_completed else min(100, int(round((cur / float(tgt)) * 100))) if tgt > 0 else 0
        items.append(
            {
                "id": ch["id"],
                "title": ch["title"],
                "description": ch["description"],
                "reward_score": ch["reward_score"],
                "reward_coins": ch["reward_coins"],
                "icon": ch["icon"],
                "progress": tgt if is_completed else cur,
                "target": tgt,
                "progress_pct": pct,
                "completed": is_completed,
                "completed_at": completed_at,
            }
        )
    return items


def get_player_achievements_view(conn: sqlite3.Connection, participant_id: str) -> list[dict[str, Any]]:
    """Return all achievements with unlocked flag and timestamp."""
    unlocked = {
        r["achievement_id"]: r["unlocked_at"]
        for r in conn.execute(
            "SELECT achievement_id, unlocked_at FROM player_achievements WHERE participant_id = ?",
            (participant_id,),
        ).fetchall()
    }
    return [
        {
            **ach,
            "unlocked": ach["id"] in unlocked,
            "unlocked_at": unlocked.get(ach["id"]),
        }
        for ach in config.ACHIEVEMENTS
    ]


def compute_dataset_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compute global dataset collection metrics, balance score, and underrepresented digits."""
    counts = get_global_digit_counts(conn)
    total_valid = sum(counts.values())
    removed_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM samples WHERE status = 'removed'"
    ).fetchone()
    total_removed = int(removed_row["cnt"]) if removed_row else 0

    contrib_row = conn.execute(
        "SELECT COUNT(DISTINCT participant_id) AS cnt FROM samples WHERE status = 'valid'"
    ).fetchone()
    active_contributors = int(contrib_row["cnt"]) if contrib_row else 0

    players_row = conn.execute("SELECT COUNT(*) AS cnt FROM participants").fetchone()
    total_players = int(players_row["cnt"]) if players_row else 0

    values = [counts[d] for d in config.DIGITS]
    mean_c = total_valid / 10.0 if total_valid > 0 else 0.0
    min_c = min(values)
    max_c = max(values)

    if total_valid == 0:
        balance_score = 100
        underrepresented: list[int] = []
    else:
        # Normalized Shannon entropy over 10 classes (0..100%)
        entropy = 0.0
        for c in values:
            if c > 0:
                p = c / float(total_valid)
                entropy -= p * math.log(p)
        balance_score = int(round((entropy / math.log(10.0)) * 100))

        underrepresented = [
            d
            for d in config.DIGITS
            if (counts[d] < 0.8 * mean_c) or (max_c > min_c and counts[d] == min_c)
        ]

    target_per_digit = max(config.DEFAULT_DIGIT_TARGET, max_c)
    return {
        "total_valid_samples": total_valid,
        "total_removed_samples": total_removed,
        "active_contributors": active_contributors,
        "total_players": total_players,
        "digit_counts": {str(d): counts[d] for d in config.DIGITS},
        "min_count": min_c,
        "max_count": max_c,
        "mean_count": round(mean_c, 2),
        "balance_score": balance_score,
        "underrepresented_digits": underrepresented,
        "target_per_digit": target_per_digit,
    }
