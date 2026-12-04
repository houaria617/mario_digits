"""Application configuration, constants, levels, challenges, and achievements."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

IS_VERCEL = bool(os.environ.get("VERCEL"))
DATABASE_URL = (
    os.environ.get("POSTGRES_URL")
    or os.environ.get("DATABASE_URL")
    or ""
).strip()

_default_data_dir = "/tmp/mario_digit_data" if IS_VERCEL else str(BASE_DIR / "data")
DATA_DIR = Path(os.environ.get("MARIO_DATA_DIR", _default_data_dir))
DB_PATH = DATA_DIR / "game.db"
ORIGINAL_DIR = DATA_DIR / "original"
PREPROCESSED_DIR = DATA_DIR / "preprocessed"

STORAGE_MODE = "postgres" if DATABASE_URL else ("ephemeral_sqlite" if IS_VERCEL else "sqlite")

ADMIN_PASSCODE = os.environ.get("MARIO_ADMIN_KEY", "mario-admin-2026")

DIGITS = list(range(10))
PREPROCESSED_SIZE = 28
CANVAS_TARGET_BOX = 20
DEFAULT_DIGIT_TARGET = 50  # Global per-digit milestone target shown in UI

ALLOWED_AVATARS = ["mario", "luigi", "toad", "yoshi", "peach", "star"]

# Mario world progression based on total valid samples contributed
LEVELS = [
    {"level": 1, "min_samples": 0, "world": "World 1-1", "name": "Mushroom Plains", "rank": "Toad Recruit"},
    {"level": 2, "min_samples": 10, "world": "World 1-2", "name": "Underground Cavern", "rank": "Goomba Stomper"},
    {"level": 3, "min_samples": 25, "world": "World 2-1", "name": "Coin Skyway", "rank": "Coin Collector"},
    {"level": 4, "min_samples": 50, "world": "World 3-1", "name": "Pipe Kingdom", "rank": "Super Jumper"},
    {"level": 5, "min_samples": 100, "world": "World 4-1", "name": "Starry Fortress", "rank": "Fire Flower Ace"},
    {"level": 6, "min_samples": 200, "world": "World 5-1", "name": "Cloudtop Citadel", "rank": "Star Hero"},
    {"level": 7, "min_samples": 350, "world": "World 8-4", "name": "Bowser's Castle", "rank": "Grand Digit Champion"},
]

# Challenges evaluated against each player's personal valid collection stats
CHALLENGES = [
    {
        "id": "first_jump",
        "title": "First Jump!",
        "description": "Collect 10 handwritten digits",
        "reward_score": 250,
        "reward_coins": 5,
        "type": "total_samples",
        "target": 10,
        "icon": "mushroom",
    },
    {
        "id": "rainbow_run",
        "title": "Rainbow Run (0-9)",
        "description": "Collect at least 1 sample of all 10 digits (0-9)",
        "reward_score": 500,
        "reward_coins": 10,
        "type": "distinct_digits",
        "target": 10,
        "icon": "star",
    },
    {
        "id": "lucky_seven",
        "title": "Lucky Seven Quest",
        "description": "Collect 20 samples of digit 7",
        "reward_score": 600,
        "reward_coins": 15,
        "type": "specific_digit",
        "digit": 7,
        "target": 20,
        "icon": "coin",
    },
    {
        "id": "zero_to_hero",
        "title": "Zero to Hero",
        "description": "Collect 15 samples of digit 0",
        "reward_score": 400,
        "reward_coins": 10,
        "type": "specific_digit",
        "digit": 0,
        "target": 15,
        "icon": "pipe",
    },
    {
        "id": "dataset_balancer",
        "title": "Dataset Balancer",
        "description": "Submit 10 underrepresented Bonus-Need digits",
        "reward_score": 450,
        "reward_coins": 12,
        "type": "bonus_digits",
        "target": 10,
        "icon": "flower",
    },
    {
        "id": "balanced_kingdom",
        "title": "Balanced Kingdom",
        "description": "Collect at least 5 samples of every digit (0-9)",
        "reward_score": 800,
        "reward_coins": 20,
        "type": "min_per_digit",
        "target": 5,
        "icon": "crown",
    },
    {
        "id": "century_club",
        "title": "Century Club",
        "description": "Reach 100 total valid submissions",
        "reward_score": 1000,
        "reward_coins": 25,
        "type": "total_samples",
        "target": 100,
        "icon": "flag",
    },
    {
        "id": "grand_collector",
        "title": "Grand Collector",
        "description": "Reach 250 total valid submissions",
        "reward_score": 2000,
        "reward_coins": 50,
        "type": "total_samples",
        "target": 250,
        "icon": "castle",
    },
]

ACHIEVEMENTS = [
    {
        "id": "first_coin",
        "title": "First Coin",
        "description": "Submit your very first valid handwritten digit",
        "icon": "coin",
    },
    {
        "id": "ten_up",
        "title": "10-Up Explorer",
        "description": "Reach 10 valid digit submissions",
        "icon": "mushroom",
    },
    {
        "id": "full_spectrum",
        "title": "Full Spectrum",
        "description": "Draw every digit from 0 to 9 at least once",
        "icon": "star",
    },
    {
        "id": "fire_streak",
        "title": "Fire Flower Streak",
        "description": "Achieve a 10-submission valid streak",
        "icon": "flower",
    },
    {
        "id": "star_power",
        "title": "Super Star Combo",
        "description": "Achieve a 25-submission valid streak",
        "icon": "star",
    },
    {
        "id": "balance_guardian",
        "title": "Balance Guardian",
        "description": "Submit 5 underrepresented Bonus-Need digits",
        "icon": "pipe",
    },
    {
        "id": "half_century",
        "title": "Half Century",
        "description": "Reach 50 valid digit submissions",
        "icon": "mushroom",
    },
    {
        "id": "castle_conqueror",
        "title": "Castle Conqueror",
        "description": "Reach 100 valid digit submissions",
        "icon": "castle",
    },
    {
        "id": "digit_specialist",
        "title": "Digit Specialist",
        "description": "Collect 20 or more samples of any single digit",
        "icon": "crown",
    },
]


def ensure_data_dirs() -> None:
    """Create runtime data directories if they do not exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ORIGINAL_DIR.mkdir(parents=True, exist_ok=True)
    PREPROCESSED_DIR.mkdir(parents=True, exist_ok=True)
