"""Project-wide constants and paths."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("LINEPROOF_DATA_DIR", REPO_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = Path(os.environ.get("LINEPROOF_ARTIFACTS_DIR", REPO_ROOT / "artifacts"))
REPORTS_DIR = Path(os.environ.get("LINEPROOF_REPORTS_DIR", REPO_ROOT / "reports"))
FRONTEND_DIST = Path(os.environ.get("LINEPROOF_FRONTEND_DIST", REPO_ROOT / "frontend" / "dist"))

MIRROR_REPO = "https://github.com/huhao930422-debug/football-odds-mirror.git"
STATSBOMB_BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"

LEAGUES = {
    "E0": {"name": "Premier League", "dir": "premier-league", "country": "England"},
    "SP1": {"name": "La Liga", "dir": "la-liga", "country": "Spain"},
    "I1": {"name": "Serie A", "dir": "serie-a", "country": "Italy"},
    "D1": {"name": "Bundesliga", "dir": "bundesliga", "country": "Germany"},
    "F1": {"name": "Ligue 1", "dir": "ligue-1", "country": "France"},
}

SEASON_LABELS = {
    "1920": "2019-20",
    "2021": "2020-21",
    "2122": "2021-22",
    "2223": "2022-23",
    "2324": "2023-24",
    "2425": "2024-25",
}
SEASON_START = {code: 2000 + int(code[:2]) for code in SEASON_LABELS}

TRAIN_SEASONS = ["2019-20", "2020-21"]
VALIDATION_SEASON = "2021-22"
WALK_FORWARD_FOLDS = [
    {"test": "2022-23", "train": ["2019-20", "2020-21"], "validation": "2021-22"},
    {"test": "2023-24", "train": ["2019-20", "2020-21", "2021-22"], "validation": "2022-23"},
    {"test": "2024-25", "train": ["2019-20", "2020-21", "2021-22", "2022-23"], "validation": "2023-24"},
]
ALL_SEASONS = list(SEASON_LABELS.values())

STATSBOMB_XG_COMPS = [
    {"competition_id": 7, "season_id": 235, "label": "Ligue 1 2022/23"},
    {"competition_id": 43, "season_id": 106, "label": "FIFA World Cup 2022"},
    {"competition_id": 55, "season_id": 282, "label": "UEFA Euro 2024"},
]
REPLAY_COMP = {"competition_id": 7, "season_id": 235}
