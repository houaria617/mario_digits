"""Starlette ASGI application for Super Mario Handwritten Digit Quest."""

from __future__ import annotations

import random
import re
import sqlite3
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from backend import auth, config, database, exporter, gamification, preprocessing

USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{2,24}$")


def _build_player_summary(conn: sqlite3.Connection, participant_id: str) -> dict[str, Any]:
    """Assemble full public/private player summary with level and valid sample counts."""
    row = conn.execute(
        """
        SELECT
            p.id,
            p.username,
            p.avatar,
            p.score,
            p.coins,
            p.streak,
            p.best_streak,
            p.bonus_digits_count,
            p.invalid_attempts,
            p.created_at,
            COUNT(CASE WHEN s.status = 'valid' THEN 1 END) AS valid_samples,
            (SELECT COUNT(*) FROM player_achievements pa WHERE pa.participant_id = p.id) AS achievements_count,
            (SELECT COUNT(*) FROM player_challenges pc WHERE pc.participant_id = p.id) AS challenges_count
        FROM participants p
        LEFT JOIN samples s ON s.participant_id = p.id
        WHERE p.id = ?
        GROUP BY
            p.id, p.username, p.avatar, p.score, p.coins, p.streak,
            p.best_streak, p.bonus_digits_count, p.invalid_attempts, p.created_at
        """,
        (participant_id,),
    ).fetchone()

    if row is None:
        return {}

    valid_samples = int(row["valid_samples"] or 0)
    level_info = gamification.compute_level_info(valid_samples)
    return {
        "id": row["id"],
        "username": row["username"],
        "avatar": row["avatar"],
        "score": int(row["score"]),
        "coins": int(row["coins"]),
        "streak": int(row["streak"]),
        "best_streak": int(row["best_streak"]),
        "bonus_digits_count": int(row["bonus_digits_count"]),
        "invalid_attempts": int(row["invalid_attempts"]),
        "valid_samples": valid_samples,
        "achievements_count": int(row["achievements_count"] or 0),
        "challenges_count": int(row["challenges_count"] or 0),
        "created_at": row["created_at"],
        "level_info": level_info,
    }


def _get_authenticated_player_id(request: Request, conn: sqlite3.Connection) -> Optional[str]:
    """Resolve the current player participant_id from request token or cookie."""
    token = auth.extract_token(request)
    session = auth.get_session_record(conn, token)
    if session is None or not session["participant_id"]:
        return None
    return str(session["participant_id"])


def _is_admin_authenticated(request: Request, conn: sqlite3.Connection) -> bool:
    """Verify whether the caller holds a valid admin session token."""
    token = (
        request.headers.get("x-admin-token")
        or request.cookies.get("mario_admin_token")
        or request.query_params.get("admin_token")
    )
    if not token:
        token = auth.extract_token(request)
    session = auth.get_session_record(conn, token)
    return bool(session is not None and int(session["is_admin"]) == 1)


async def _read_json(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
        if not isinstance(data, dict):
            return {}
        return data
    except Exception:
        return {}


async def health(request: Request) -> JSONResponse:
    return JSONResponse({
        "ok": True,
        "app": "Super Mario Digit Quest",
        "storage_mode": config.STORAGE_MODE,
    })


async def public_stats(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        stats = gamification.compute_dataset_stats(conn)
        top_rows = conn.execute(
            """
            SELECT
                p.id,
                p.username,
                p.avatar,
                p.score,
                p.coins,
                COUNT(CASE WHEN s.status = 'valid' THEN 1 END) AS valid_samples
            FROM participants p
            LEFT JOIN samples s ON s.participant_id = p.id
            GROUP BY p.id, p.username, p.avatar, p.score, p.coins, p.created_at
            ORDER BY p.score DESC, valid_samples DESC, p.created_at ASC
            LIMIT 5
            """
        ).fetchall()
        top_players = []
        for idx, r in enumerate(top_rows, start=1):
            lvl = gamification.compute_level_info(int(r["valid_samples"] or 0))
            top_players.append(
                {
                    "rank": idx,
                    "username": r["username"],
                    "avatar": r["avatar"],
                    "score": int(r["score"]),
                    "coins": int(r["coins"]),
                    "valid_samples": int(r["valid_samples"] or 0),
                    "world": lvl["world"],
                    "level": lvl["level"],
                }
            )
    return JSONResponse({"dataset_stats": stats, "top_players": top_players})


def _generate_hero_username(conn: sqlite3.Connection) -> str:
    """Generate a unique Mario-themed default hero name."""
    prefixes = ["Mario", "Luigi", "Toad", "Yoshi", "Peach", "Star", "Koopa", "Cloud"]
    for _ in range(25):
        candidate = f"{random.choice(prefixes)}{random.randint(100, 9999)}"
        exists = conn.execute(
            "SELECT 1 FROM participants WHERE LOWER(username) = LOWER(?)",
            (candidate,),
        ).fetchone()
        if exists is None:
            return candidate
    return f"Hero_{uuid.uuid4().hex[:6]}"


async def quick_start(request: Request) -> JSONResponse:
    """Create a persistent player profile instantly with no password or login steps."""
    body = await _read_json(request)
    requested_name = str(body.get("username", "")).strip()
    avatar = str(body.get("avatar", "")).strip().lower()
    if avatar not in config.ALLOWED_AVATARS:
        avatar = random.choice(config.ALLOWED_AVATARS)

    with database.db_session() as conn:
        if requested_name:
            if not USERNAME_RE.match(requested_name):
                return JSONResponse(
                    {
                        "error": "INVALID_USERNAME",
                        "message": "Username must be 2–24 characters using letters, numbers, _ or -.",
                    },
                    status_code=400,
                )
            existing = conn.execute(
                "SELECT id FROM participants WHERE LOWER(username) = LOWER(?)",
                (requested_name,),
            ).fetchone()
            if existing is not None:
                return JSONResponse(
                    {
                        "error": "USERNAME_TAKEN",
                        "message": "That hero name is already taken! Try another name.",
                    },
                    status_code=409,
                )
            username = requested_name
        else:
            username = _generate_hero_username(conn)

        pid = f"p_{uuid.uuid4().hex[:12]}"
        now = auth.utc_now_iso()
        conn.execute(
            """
            INSERT INTO participants (id, username, password_hash, avatar, created_at)
            VALUES (?, ?, '', ?, ?)
            """,
            (pid, username, avatar, now),
        )
        token = auth.create_session(conn, participant_id=pid, is_admin=False)
        player = _build_player_summary(conn, pid)

    resp = JSONResponse({"token": token, "player": player}, status_code=201)
    resp.set_cookie("mario_token", token, httponly=True, samesite="lax", max_age=14 * 86400)
    return resp


async def update_profile(request: Request) -> JSONResponse:
    """Allow players to customize their nickname or avatar without any password."""
    body = await _read_json(request)
    with database.db_session() as conn:
        pid = _get_authenticated_player_id(request, conn)
        if not pid:
            return JSONResponse({"error": "UNAUTHORIZED", "message": "Player session not found."}, status_code=401)

        new_username = body.get("username")
        new_avatar = body.get("avatar")

        if new_username is not None:
            cleaned = str(new_username).strip()
            if not USERNAME_RE.match(cleaned):
                return JSONResponse(
                    {
                        "error": "INVALID_USERNAME",
                        "message": "Nickname must be 2–24 characters using letters, numbers, _ or -.",
                    },
                    status_code=400,
                )
            dup = conn.execute(
                "SELECT id FROM participants WHERE LOWER(username) = LOWER(?) AND id != ?",
                (cleaned, pid),
            ).fetchone()
            if dup is not None:
                return JSONResponse(
                    {"error": "USERNAME_TAKEN", "message": "That hero name is already taken!"},
                    status_code=409,
                )
            conn.execute("UPDATE participants SET username = ? WHERE id = ?", (cleaned, pid))

        if new_avatar is not None:
            av = str(new_avatar).strip().lower()
            if av in config.ALLOWED_AVATARS:
                conn.execute("UPDATE participants SET avatar = ? WHERE id = ?", (av, pid))

        player = _build_player_summary(conn, pid)
    return JSONResponse({"player": player})


async def me(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        pid = _get_authenticated_player_id(request, conn)
        if not pid:
            return JSONResponse({"error": "UNAUTHORIZED", "message": "Not signed in."}, status_code=401)
        player = _build_player_summary(conn, pid)
        if not player:
            return JSONResponse({"error": "UNAUTHORIZED", "message": "Player not found."}, status_code=401)
    return JSONResponse({"player": player})


async def next_digit(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        pid = _get_authenticated_player_id(request, conn)
        if not pid:
            return JSONResponse({"error": "UNAUTHORIZED", "message": "Sign in to play!"}, status_code=401)
        exclude_raw = request.query_params.get("exclude")
        exclude_digit: Optional[int] = None
        if exclude_raw is not None and exclude_raw.isdigit():
            val = int(exclude_raw)
            if 0 <= val <= 9:
                exclude_digit = val
        target = gamification.select_next_digit(conn, exclude_digit=exclude_digit)
    return JSONResponse(target)


async def submit_sample(request: Request) -> JSONResponse:
    body = await _read_json(request)
    raw_digit = body.get("digit")
    image_data = body.get("image_data", "")

    if isinstance(raw_digit, bool) or not isinstance(raw_digit, int) or raw_digit < 0 or raw_digit > 9:
        return JSONResponse(
            {"error": "INVALID_DIGIT", "message": "Target must be an integer digit from 0 to 9."},
            status_code=400,
        )

    try:
        stroke_count = max(0, int(body.get("stroke_count", 0)))
    except (TypeError, ValueError):
        stroke_count = 0
    try:
        draw_duration_ms = max(0, int(body.get("draw_duration_ms", 0)))
    except (TypeError, ValueError):
        draw_duration_ms = 0

    with database.db_session() as conn:
        pid = _get_authenticated_player_id(request, conn)
        if not pid:
            return JSONResponse({"error": "UNAUTHORIZED", "message": "Sign in to submit digits!"}, status_code=401)

        try:
            processed = preprocessing.validate_and_preprocess(str(image_data))
        except preprocessing.SampleValidationError as exc:
            conn.execute(
                "UPDATE participants SET invalid_attempts = invalid_attempts + 1 WHERE id = ?",
                (pid,),
            )
            return JSONResponse({"error": exc.code, "message": exc.message}, status_code=400)

        # Reject accidental exact duplicate submissions by the same participant
        dup = conn.execute(
            """
            SELECT id FROM samples
            WHERE participant_id = ? AND original_sha256 = ? AND status = 'valid'
            LIMIT 1
            """,
            (pid, processed.original_sha256),
        ).fetchone()
        if dup is not None:
            conn.execute(
                "UPDATE participants SET invalid_attempts = invalid_attempts + 1 WHERE id = ?",
                (pid,),
            )
            return JSONResponse(
                {
                    "error": "DUPLICATE_SUBMISSION",
                    "message": "Duplicate drawing detected! Clear the pad and draw a fresh sample.",
                },
                status_code=409,
            )

        # Determine pre-submission level & global need status
        before_player = _build_player_summary(conn, pid)
        before_level = before_player["level_info"]["level"]

        global_counts = gamification.get_global_digit_counts(conn)
        is_bonus = gamification.is_digit_bonus_need(raw_digit, global_counts)

        p_row = conn.execute(
            "SELECT streak, best_streak FROM participants WHERE id = ?",
            (pid,),
        ).fetchone()
        new_streak = int(p_row["streak"]) + 1
        new_best_streak = max(int(p_row["best_streak"]), new_streak)
        reward = gamification.calculate_submission_reward(new_streak, is_bonus)

        sample_id = f"s_{uuid.uuid4().hex[:16]}"
        orig_rel = f"original/{sample_id}.png"
        prep_rel = f"preprocessed/{sample_id}.png"
        database.save_sample_files(orig_rel, prep_rel, processed.original_bytes, processed.preprocessed_bytes)
        orig_blob = processed.original_bytes if database.is_postgres() else None
        prep_blob = processed.preprocessed_bytes if database.is_postgres() else None

        now = auth.utc_now_iso()
        conn.execute(
            """
            INSERT INTO samples (
                id, participant_id, digit, original_path, preprocessed_path,
                original_blob, preprocessed_blob,
                original_sha256, preprocessed_sha256, original_width, original_height,
                active_pixel_ratio, stroke_count, draw_duration_ms,
                points_awarded, coins_awarded, is_bonus_need, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'valid', ?)
            """,
            (
                sample_id,
                pid,
                raw_digit,
                orig_rel,
                prep_rel,
                orig_blob,
                prep_blob,
                processed.original_sha256,
                processed.preprocessed_sha256,
                processed.original_width,
                processed.original_height,
                processed.active_pixel_ratio,
                stroke_count,
                draw_duration_ms,
                reward["total_points"],
                reward["coins"],
                1 if is_bonus else 0,
                now,
            ),
        )

        conn.execute(
            """
            UPDATE participants
            SET
                score = score + ?,
                coins = coins + ?,
                streak = ?,
                best_streak = ?,
                bonus_digits_count = bonus_digits_count + ?
            WHERE id = ?
            """,
            (
                reward["total_points"],
                reward["coins"],
                new_streak,
                new_best_streak,
                1 if is_bonus else 0,
                pid,
            ),
        )

        prog = gamification.evaluate_progression(conn, pid)
        after_player = _build_player_summary(conn, pid)
        after_level_info = after_player["level_info"]
        leveled_up = after_level_info["level"] > before_level

        next_target = gamification.select_next_digit(conn, exclude_digit=raw_digit)

    return JSONResponse(
        {
            "sample": {
                "id": sample_id,
                "digit": raw_digit,
                "is_bonus_need": is_bonus,
                "original_url": f"/api/samples/{sample_id}/image/original",
                "preprocessed_url": f"/api/samples/{sample_id}/image/preprocessed",
                "created_at": now,
            },
            "reward": {
                **reward,
                "new_streak": new_streak,
                "is_bonus_need": is_bonus,
            },
            "new_challenges": prog["new_challenges"],
            "new_achievements": prog["new_achievements"],
            "bonus_score_earned": prog["bonus_score_earned"],
            "bonus_coins_earned": prog["bonus_coins_earned"],
            "leveled_up": leveled_up,
            "player": after_player,
            "next_target": next_target,
        },
        status_code=201,
    )


async def sample_image(request: Request) -> Response:
    sample_id = request.path_params["sample_id"]
    kind = request.path_params["kind"]
    if kind not in ("original", "preprocessed"):
        return JSONResponse({"error": "INVALID_KIND"}, status_code=400)

    with database.db_session() as conn:
        row = conn.execute(
            "SELECT original_path, preprocessed_path, original_blob, preprocessed_blob FROM samples WHERE id = ?",
            (sample_id,),
        ).fetchone()
        if row is None:
            return JSONResponse({"error": "NOT_FOUND"}, status_code=404)
        img_bytes = database.load_sample_bytes(row, kind)

    if img_bytes is None:
        return JSONResponse({"error": "FILE_NOT_FOUND"}, status_code=404)

    return Response(content=img_bytes, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


async def player_dashboard(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        pid = _get_authenticated_player_id(request, conn)
        if not pid:
            return JSONResponse({"error": "UNAUTHORIZED", "message": "Sign in to view your dashboard."}, status_code=401)

        player = _build_player_summary(conn, pid)
        digit_counts = gamification.get_player_digit_counts(conn, pid)
        challenges = gamification.get_player_challenges_view(conn, pid)
        achievements = gamification.get_player_achievements_view(conn, pid)
        global_stats = gamification.compute_dataset_stats(conn)

        recent_rows = conn.execute(
            """
            SELECT id, digit, is_bonus_need, points_awarded, coins_awarded, created_at
            FROM samples
            WHERE participant_id = ? AND status = 'valid'
            ORDER BY created_at DESC
            LIMIT 12
            """,
            (pid,),
        ).fetchall()
        recent_samples = [
            {
                "id": r["id"],
                "digit": int(r["digit"]),
                "is_bonus_need": bool(r["is_bonus_need"]),
                "points_awarded": int(r["points_awarded"]),
                "coins_awarded": int(r["coins_awarded"]),
                "original_url": f"/api/samples/{r['id']}/image/original",
                "preprocessed_url": f"/api/samples/{r['id']}/image/preprocessed",
                "created_at": r["created_at"],
            }
            for r in recent_rows
        ]

    return JSONResponse(
        {
            "player": player,
            "digit_counts": {str(d): digit_counts[d] for d in config.DIGITS},
            "challenges": challenges,
            "achievements": achievements,
            "recent_samples": recent_samples,
            "global_stats": global_stats,
        }
    )


async def leaderboard(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        current_pid = _get_authenticated_player_id(request, conn)
        rows = conn.execute(
            """
            SELECT
                p.id,
                p.username,
                p.avatar,
                p.score,
                p.coins,
                p.best_streak,
                p.created_at,
                COUNT(CASE WHEN s.status = 'valid' THEN 1 END) AS valid_samples,
                (SELECT COUNT(*) FROM player_achievements pa WHERE pa.participant_id = p.id) AS achievements_count
            FROM participants p
            LEFT JOIN samples s ON s.participant_id = p.id
            GROUP BY p.id, p.username, p.avatar, p.score, p.coins, p.best_streak, p.created_at
            ORDER BY p.score DESC, valid_samples DESC, p.created_at ASC
            """
        ).fetchall()

        entries = []
        current_player_entry = None
        for idx, r in enumerate(rows, start=1):
            valid_samples = int(r["valid_samples"] or 0)
            lvl = gamification.compute_level_info(valid_samples)
            is_me = bool(current_pid and r["id"] == current_pid)
            entry = {
                "rank": idx,
                "participant_id": r["id"],
                "username": r["username"],
                "avatar": r["avatar"],
                "score": int(r["score"]),
                "coins": int(r["coins"]),
                "valid_samples": valid_samples,
                "best_streak": int(r["best_streak"]),
                "level": lvl["level"],
                "world": lvl["world"],
                "world_rank": lvl["rank"],
                "achievements_count": int(r["achievements_count"] or 0),
                "is_current_player": is_me,
            }
            if idx <= 50:
                entries.append(entry)
            if is_me:
                current_player_entry = entry

    return JSONResponse(
        {
            "entries": entries,
            "current_player": current_player_entry,
            "total_players": len(rows),
        }
    )


async def admin_login(request: Request) -> JSONResponse:
    body = await _read_json(request)
    passcode = str(body.get("passcode", ""))
    if not auth.verify_admin_passcode(passcode):
        return JSONResponse(
            {"error": "INVALID_ADMIN_KEY", "message": "Invalid Castle Admin passcode."},
            status_code=401,
        )

    with database.db_session() as conn:
        admin_token = auth.create_session(conn, participant_id=None, is_admin=True)

    resp = JSONResponse({"admin_token": admin_token, "ok": True})
    resp.set_cookie("mario_admin_token", admin_token, httponly=True, samesite="lax", max_age=14 * 86400)
    return resp


async def admin_status(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        is_admin = _is_admin_authenticated(request, conn)
    return JSONResponse({"is_admin": is_admin})


async def admin_overview(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        if not _is_admin_authenticated(request, conn):
            return JSONResponse({"error": "ADMIN_REQUIRED", "message": "Admin authentication required."}, status_code=401)

        stats = gamification.compute_dataset_stats(conn)
        p_rows = conn.execute(
            """
            SELECT
                p.id,
                p.username,
                p.avatar,
                p.score,
                p.coins,
                p.invalid_attempts,
                p.created_at,
                COUNT(CASE WHEN s.status = 'valid' THEN 1 END) AS valid_samples,
                COUNT(CASE WHEN s.status = 'removed' THEN 1 END) AS removed_samples
            FROM participants p
            LEFT JOIN samples s ON s.participant_id = p.id
            GROUP BY p.id, p.username, p.avatar, p.score, p.coins, p.invalid_attempts, p.created_at
            ORDER BY valid_samples DESC, p.score DESC
            """
        ).fetchall()

        per_player_digits: dict[str, dict[str, int]] = {}
        digit_rows = conn.execute(
            """
            SELECT participant_id, digit, COUNT(*) AS cnt
            FROM samples
            WHERE status = 'valid'
            GROUP BY participant_id, digit
            """
        ).fetchall()
        for dr in digit_rows:
            pid = str(dr["participant_id"])
            if pid not in per_player_digits:
                per_player_digits[pid] = {str(d): 0 for d in config.DIGITS}
            per_player_digits[pid][str(int(dr["digit"]))] = int(dr["cnt"])

        participants = []
        for r in p_rows:
            pid = str(r["id"])
            participants.append(
                {
                    "id": pid,
                    "username": r["username"],
                    "avatar": r["avatar"],
                    "score": int(r["score"]),
                    "coins": int(r["coins"]),
                    "valid_samples": int(r["valid_samples"] or 0),
                    "removed_samples": int(r["removed_samples"] or 0),
                    "invalid_attempts": int(r["invalid_attempts"]),
                    "created_at": r["created_at"],
                    "digit_counts": per_player_digits.get(pid, {str(d): 0 for d in config.DIGITS}),
                }
            )

    return JSONResponse({
        "dataset_stats": stats,
        "participants": participants,
        "storage_mode": config.STORAGE_MODE,
    })


async def admin_samples(request: Request) -> JSONResponse:
    with database.db_session() as conn:
        if not _is_admin_authenticated(request, conn):
            return JSONResponse({"error": "ADMIN_REQUIRED", "message": "Admin authentication required."}, status_code=401)

        digit_param = request.query_params.get("digit", "all")
        participant_param = request.query_params.get("participant_id", "all")
        status_param = request.query_params.get("status", "valid")
        try:
            limit = max(1, min(200, int(request.query_params.get("limit", "48"))))
        except ValueError:
            limit = 48
        try:
            offset = max(0, int(request.query_params.get("offset", "0")))
        except ValueError:
            offset = 0

        where_clauses = []
        params: list[Any] = []

        if digit_param != "all" and digit_param.isdigit():
            d_val = int(digit_param)
            if 0 <= d_val <= 9:
                where_clauses.append("s.digit = ?")
                params.append(d_val)

        if participant_param and participant_param != "all":
            where_clauses.append("s.participant_id = ?")
            params.append(participant_param)

        if status_param in ("valid", "removed"):
            where_clauses.append("s.status = ?")
            params.append(status_param)

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        total_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM samples s {where_sql}",
            tuple(params),
        ).fetchone()
        total = int(total_row["cnt"]) if total_row else 0

        rows = conn.execute(
            f"""
            SELECT
                s.id,
                s.participant_id,
                p.username,
                s.digit,
                s.original_width,
                s.original_height,
                s.active_pixel_ratio,
                s.stroke_count,
                s.draw_duration_ms,
                s.points_awarded,
                s.coins_awarded,
                s.is_bonus_need,
                s.status,
                s.removal_reason,
                s.created_at
            FROM samples s
            JOIN participants p ON p.id = s.participant_id
            {where_sql}
            ORDER BY s.created_at DESC
            LIMIT ? OFFSET ?
            """,
            tuple(params + [limit, offset]),
        ).fetchall()

        items = [
            {
                "id": r["id"],
                "participant_id": r["participant_id"],
                "username": r["username"],
                "digit": int(r["digit"]),
                "original_width": int(r["original_width"]),
                "original_height": int(r["original_height"]),
                "active_pixel_ratio": float(r["active_pixel_ratio"]),
                "stroke_count": int(r["stroke_count"]),
                "draw_duration_ms": int(r["draw_duration_ms"]),
                "points_awarded": int(r["points_awarded"]),
                "coins_awarded": int(r["coins_awarded"]),
                "is_bonus_need": bool(r["is_bonus_need"]),
                "status": r["status"],
                "removal_reason": r["removal_reason"],
                "created_at": r["created_at"],
                "original_url": f"/api/samples/{r['id']}/image/original",
                "preprocessed_url": f"/api/samples/{r['id']}/image/preprocessed",
            }
            for r in rows
        ]

    return JSONResponse({"samples": items, "total": total, "limit": limit, "offset": offset})


async def admin_remove_sample(request: Request) -> JSONResponse:
    sample_id = request.path_params["sample_id"]
    body = await _read_json(request)
    reason = str(body.get("reason", "Removed by administrator during quality review")).strip()[:200]

    with database.db_session() as conn:
        if not _is_admin_authenticated(request, conn):
            return JSONResponse({"error": "ADMIN_REQUIRED", "message": "Admin authentication required."}, status_code=401)

        row = conn.execute(
            "SELECT id, participant_id, status, points_awarded, coins_awarded FROM samples WHERE id = ?",
            (sample_id,),
        ).fetchone()
        if row is None:
            return JSONResponse({"error": "NOT_FOUND", "message": "Sample not found."}, status_code=404)

        if row["status"] == "removed":
            return JSONResponse({"ok": True, "already_removed": True})

        conn.execute(
            "UPDATE samples SET status = 'removed', removal_reason = ? WHERE id = ?",
            (reason, sample_id),
        )
        p_row = conn.execute(
            "SELECT score, coins FROM participants WHERE id = ?",
            (row["participant_id"],),
        ).fetchone()
        if p_row is not None:
            new_score = max(0, int(p_row["score"]) - int(row["points_awarded"]))
            new_coins = max(0, int(p_row["coins"]) - int(row["coins_awarded"]))
            conn.execute(
                "UPDATE participants SET score = ?, coins = ? WHERE id = ?",
                (new_score, new_coins, row["participant_id"]),
            )
    return JSONResponse({"ok": True, "status": "removed"})


async def admin_restore_sample(request: Request) -> JSONResponse:
    sample_id = request.path_params["sample_id"]
    with database.db_session() as conn:
        if not _is_admin_authenticated(request, conn):
            return JSONResponse({"error": "ADMIN_REQUIRED", "message": "Admin authentication required."}, status_code=401)

        row = conn.execute(
            "SELECT id, participant_id, status, points_awarded, coins_awarded FROM samples WHERE id = ?",
            (sample_id,),
        ).fetchone()
        if row is None:
            return JSONResponse({"error": "NOT_FOUND", "message": "Sample not found."}, status_code=404)

        if row["status"] == "valid":
            return JSONResponse({"ok": True, "already_valid": True})

        conn.execute(
            "UPDATE samples SET status = 'valid', removal_reason = NULL WHERE id = ?",
            (sample_id,),
        )
        conn.execute(
            """
            UPDATE participants
            SET score = score + ?, coins = coins + ?
            WHERE id = ?
            """,
            (int(row["points_awarded"]), int(row["coins_awarded"]), row["participant_id"]),
        )
    return JSONResponse({"ok": True, "status": "valid"})


async def admin_export(request: Request) -> Response:
    with database.db_session() as conn:
        if not _is_admin_authenticated(request, conn):
            return JSONResponse({"error": "ADMIN_REQUIRED", "message": "Admin authentication required."}, status_code=401)
        zip_bytes = exporter.build_dataset_zip(conn)

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="mario_digit_dataset.zip"',
            "Cache-Control": "no-store",
        },
    )


async def index_page(request: Request) -> Response:
    index_path = config.FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse({"error": "FRONTEND_MISSING"}, status_code=404)
    return FileResponse(str(index_path), media_type="text/html")


@asynccontextmanager
async def lifespan(app: Starlette):
    database.init_db()
    yield


def create_app() -> Starlette:
    routes = [
        Route("/api/health", health, methods=["GET"]),
        Route("/api/stats/public", public_stats, methods=["GET"]),
        Route("/api/player/start", quick_start, methods=["POST"]),
        Route("/api/player/profile", update_profile, methods=["PATCH"]),
        Route("/api/auth/me", me, methods=["GET"]),
        Route("/api/game/next-digit", next_digit, methods=["GET"]),
        Route("/api/samples", submit_sample, methods=["POST"]),
        Route("/api/samples/{sample_id}/image/{kind}", sample_image, methods=["GET"]),
        Route("/api/player/dashboard", player_dashboard, methods=["GET"]),
        Route("/api/leaderboard", leaderboard, methods=["GET"]),
        Route("/api/admin/login", admin_login, methods=["POST"]),
        Route("/api/admin/status", admin_status, methods=["GET"]),
        Route("/api/admin/overview", admin_overview, methods=["GET"]),
        Route("/api/admin/samples", admin_samples, methods=["GET"]),
        Route("/api/admin/samples/{sample_id}/remove", admin_remove_sample, methods=["POST"]),
        Route("/api/admin/samples/{sample_id}/restore", admin_restore_sample, methods=["POST"]),
        Route("/api/admin/export", admin_export, methods=["GET"]),
        Route("/", index_page, methods=["GET"]),
    ]

    if (config.FRONTEND_DIR / "css").exists():
        routes.append(Mount("/css", app=StaticFiles(directory=str(config.FRONTEND_DIR / "css")), name="css"))
    if (config.FRONTEND_DIR / "js").exists():
        routes.append(Mount("/js", app=StaticFiles(directory=str(config.FRONTEND_DIR / "js")), name="js"))

    app = Starlette(debug=False, routes=routes, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )
    return app


app = create_app()
