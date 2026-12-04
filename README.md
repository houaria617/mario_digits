# Super Mario Digit Quest — Handwritten Digit Collection Game

A full-stack Super Mario-inspired web application that gamifies the collection of handwritten digit samples (`0–9`) for deep-learning Convolutional Neural Network (CNN) training.

## Features

- **Super Mario Game Experience**: Overworld sky/clouds/pipes/brick visuals, animated Question Block (`?`) targets, 8-bit Web Audio API chiptune background music & sound effects (no external audio assets required), floating coin/score popups, World progression (`World 1-1` to `World 8-4`), challenges, and badges.
- **Responsive Handwriting Canvas**: Smooth `PointerEvent` drawing supporting mouse, touch, and stylus, with Undo, Clear, anti-blank/anti-scribble guards, and instant 28×28 MNIST-style preview.
- **Balanced Dataset Collection**: Random digit selection (`0–9` only) with inverse-deficit weighting to prioritize underrepresented digits and reward 2× bonus coins.
- **Deep-Learning Ready Storage & Export**:
  - Preserves **original** PNG captures losslessly alongside **28×28 grayscale MNIST-compatible** preprocessed PNGs (white foreground on black background, aspect-preserving 20px box resize + center-of-mass alignment).
  - Exports a structured ZIP bundle (`original_images/`, `preprocessed_28x28/`, `dataset_numpy.npz`, `metadata.csv`, `metadata.json`, `splits.json`, `README_DATASET.md`).
  - Uses **participant-grouped train/val/test splitting** so all samples from a given contributor stay in the same split (preventing writer-related data leakage).
- **Persistent Leaderboard & Player Dashboard**: Live per-digit progress, achievements, challenges, recent sample gallery, and fair-play rankings.
- **Admin & Dataset Management**: Monitor global distribution & balance score, identify underrepresented digits, inspect original vs 28×28 pairs, remove/restore invalid samples (with automatic score/count adjustment), and export datasets.

## Running Locally

```bash
# Activate virtual environment (or create with uv / pip)
source .venv/bin/activate

# Start the server
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

Then open <http://localhost:8000> in your browser.

### Environment Variables

- `POSTGRES_URL` or `DATABASE_URL`: Optional PostgreSQL connection string (recommended on Vercel, e.g., Neon / Vercel Postgres / Supabase) for persistent users, scores, samples, and PNG storage across serverless invocations. When omitted, the app uses local SQLite (`./data/game.db` locally, or `/tmp/mario_digit_data/game.db` on Vercel).
- `MARIO_ADMIN_KEY`: Admin panel passcode (default: `mario-admin-2026`).
- `MARIO_DATA_DIR`: Directory for SQLite database and local image files.

## Deploying on Vercel

This repository is pre-configured for Vercel via `vercel.json`, `api/index.py`, and `requirements.txt`:

1. Push this project to a GitHub/GitLab/Bitbucket repository (or deploy with `npx vercel`).
2. Import the repository in the **Vercel Dashboard**.
3. Attach a **Neon / Vercel Postgres** database (which sets `POSTGRES_URL` / `DATABASE_URL`) and set `MARIO_ADMIN_KEY` in **Project Settings → Environment Variables**.
4. Deploy — Vercel automatically builds `api/index.py` and routes all pages and API calls through `vercel.json`.

## Running Tests

```bash
source .venv/bin/activate
pytest -v
```
