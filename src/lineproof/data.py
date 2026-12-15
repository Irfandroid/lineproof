"""Raw data fetching and canonical dataset construction."""

from __future__ import annotations

import io
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (
    LEAGUES,
    MIRROR_REPO,
    PROCESSED_DIR,
    RAW_DIR,
    SEASON_LABELS,
    SEASON_START,
)


BASE_COLUMNS = [
    "match_id", "league", "league_name", "season", "season_start", "date",
    "home_team", "away_team", "home_goals", "away_goals", "home_ht_goals", "away_ht_goals", "result",
    "home_shots", "away_shots", "home_sot", "away_sot",
    "home_corners", "away_corners", "home_fouls", "away_fouls",
    "home_yellow", "away_yellow", "home_red", "away_red",
]
ODDS_COLUMNS = [
    "ps_h", "ps_d", "ps_a", "psc_h", "psc_d", "psc_a",
    "avg_h", "avg_d", "avg_a", "avgc_h", "avgc_d", "avgc_a",
    "ps_ou_over", "ps_ou_under", "psc_ou_over", "psc_ou_under",
    "avg_ou_over", "avg_ou_under", "avgc_ou_over", "avgc_ou_under",
    "ah_line_open", "ps_ah_home_open", "ps_ah_away_open",
    "avg_ah_home_open", "avg_ah_away_open",
    "ah_line_close", "ps_ah_home_close", "ps_ah_away_close",
    "avg_ah_home_close", "avg_ah_away_close",
]
CANONICAL_COLUMNS = BASE_COLUMNS + ODDS_COLUMNS


def slugify(value: str) -> str:
    value = value.strip().lower().replace("&", "and")
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "unknown"


def _clean_text(text: str | bytes) -> str:
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig", errors="replace")
    return text.lstrip("\ufeff")


def _pick_num(df: pd.DataFrame, *names: str) -> pd.Series:
    for name in names:
        if name in df.columns:
            return pd.to_numeric(df[name].replace("", np.nan), errors="coerce")
    return pd.Series(np.nan, index=df.index, dtype=float)


def _pick_text(df: pd.DataFrame, *names: str) -> pd.Series:
    for name in names:
        if name in df.columns:
            return df[name].astype("string").str.strip()
    return pd.Series(pd.NA, index=df.index, dtype="string")


def _finalize_ids(df: pd.DataFrame, league: str) -> pd.DataFrame:
    df = df.sort_values(["date"], kind="mergesort").reset_index(drop=True)
    base_ids = (
        league.lower() + "-" + df["season"].astype(str) + "-"
        + df["date"].dt.strftime("%Y%m%d") + "-"
        + df["home_team"].map(slugify) + "-" + df["away_team"].map(slugify)
    )
    seen: dict[str, int] = {}
    ids = []
    for base in base_ids:
        count = seen.get(base, 0) + 1
        seen[base] = count
        ids.append(base if count == 1 else f"{base}-{count}")
    df["match_id"] = ids
    return df


def parse_mirror_csv(text: str | bytes, league: str, season_code: str) -> pd.DataFrame:
    """Parse one football-data.co.uk style CSV into the canonical match schema."""
    if league not in LEAGUES:
        raise ValueError(f"Unknown league code: {league}")
    if season_code not in SEASON_LABELS:
        raise ValueError(f"Unknown season code: {season_code}")
    raw = pd.read_csv(io.StringIO(_clean_text(text)), dtype=str)
    raw.columns = [c.strip() for c in raw.columns]
    for required in ("HomeTeam", "AwayTeam", "FTHG", "FTAG", "Date"):
        if required not in raw.columns:
            raise ValueError(f"Missing required column {required}")

    out = pd.DataFrame(index=raw.index)
    out["league"] = league
    out["league_name"] = LEAGUES[league]["name"]
    out["season"] = SEASON_LABELS[season_code]
    out["season_start"] = SEASON_START[season_code]
    out["date"] = pd.to_datetime(raw["Date"].astype(str).str.strip(), dayfirst=True, format="mixed", errors="coerce")
    out["home_team"] = _pick_text(raw, "HomeTeam")
    out["away_team"] = _pick_text(raw, "AwayTeam")
    out["home_goals"] = _pick_num(raw, "FTHG")
    out["away_goals"] = _pick_num(raw, "FTAG")
    out["home_ht_goals"] = _pick_num(raw, "HTHG")
    out["away_ht_goals"] = _pick_num(raw, "HTAG")
    out["result"] = _pick_text(raw, "FTR")

    stat_map = {
        "home_shots": "HS", "away_shots": "AS", "home_sot": "HST", "away_sot": "AST",
        "home_corners": "HC", "away_corners": "AC", "home_fouls": "HF", "away_fouls": "AF",
        "home_yellow": "HY", "away_yellow": "AY", "home_red": "HR", "away_red": "AR",
    }
    for target, source in stat_map.items():
        out[target] = _pick_num(raw, source)

    odds_map = {
        "ps_h": ("PSH",), "ps_d": ("PSD",), "ps_a": ("PSA",),
        "psc_h": ("PSCH",), "psc_d": ("PSCD",), "psc_a": ("PSCA",),
        "avg_h": ("AvgH",), "avg_d": ("AvgD",), "avg_a": ("AvgA",),
        "avgc_h": ("AvgCH",), "avgc_d": ("AvgCD",), "avgc_a": ("AvgCA",),
        "ps_ou_over": ("P>2.5",), "ps_ou_under": ("P<2.5",),
        "psc_ou_over": ("PC>2.5",), "psc_ou_under": ("PC<2.5",),
        "avg_ou_over": ("Avg>2.5",), "avg_ou_under": ("Avg<2.5",),
        "avgc_ou_over": ("AvgC>2.5",), "avgc_ou_under": ("AvgC<2.5",),
        "ah_line_open": ("AHh",), "ps_ah_home_open": ("PAHH",), "ps_ah_away_open": ("PAHA",),
        "avg_ah_home_open": ("AvgAHH",), "avg_ah_away_open": ("AvgAHA",),
        "ah_line_close": ("AHCh",), "ps_ah_home_close": ("PCAHH",), "ps_ah_away_close": ("PCAHA",),
        "avg_ah_home_close": ("AvgCAHH",), "avg_ah_away_close": ("AvgCAHA",),
    }
    for target, sources in odds_map.items():
        out[target] = _pick_num(raw, *sources)

    out["home_team"] = out["home_team"].astype("string").str.strip()
    out["away_team"] = out["away_team"].astype("string").str.strip()
    valid = (
        out["date"].notna()
        & out["home_team"].notna() & (out["home_team"].str.len() > 0)
        & out["away_team"].notna() & (out["away_team"].str.len() > 0)
        & out["home_goals"].notna() & out["away_goals"].notna()
    )
    out = out.loc[valid].copy()
    out["home_goals"] = out["home_goals"].astype(int)
    out["away_goals"] = out["away_goals"].astype(int)
    derived = np.where(out["home_goals"] > out["away_goals"], "H",
                       np.where(out["home_goals"] < out["away_goals"], "A", "D"))
    out["result"] = out["result"].where(out["result"].isin(["H", "D", "A"]), pd.Series(derived, index=out.index))
    out["home_team"] = out["home_team"].astype(str)
    out["away_team"] = out["away_team"].astype(str)
    out["result"] = out["result"].astype(str)
    out = _finalize_ids(out, league)
    return out[CANONICAL_COLUMNS]


def parse_j1_csv(text: str | bytes) -> pd.DataFrame:
    """Parse the J1 League all-seasons mirror file (closing odds only)."""
    raw = pd.read_csv(io.StringIO(_clean_text(text)), dtype=str)
    raw.columns = [c.strip() for c in raw.columns]
    raw = raw[raw["Season"].astype(str).str.fullmatch(r"20(?:1[5-9]|2[0-4])")].copy()
    out = pd.DataFrame(index=raw.index)
    out["league"] = "J1"
    out["league_name"] = "J1 League"
    out["season"] = raw["Season"].astype(str).str.strip()
    out["season_start"] = pd.to_numeric(out["season"], errors="coerce").astype(int)
    out["date"] = pd.to_datetime(raw["Date"].astype(str).str.strip(), dayfirst=True, errors="coerce")
    out["home_team"] = _pick_text(raw, "Home").str.strip()
    out["away_team"] = _pick_text(raw, "Away").str.strip()
    out["home_goals"] = _pick_num(raw, "HG")
    out["away_goals"] = _pick_num(raw, "AG")
    out["home_ht_goals"] = np.nan
    out["away_ht_goals"] = np.nan
    out["result"] = _pick_text(raw, "Res")
    for col in BASE_COLUMNS[13:]:
        out[col] = np.nan
    out["psc_h"] = _pick_num(raw, "PSCH")
    out["psc_d"] = _pick_num(raw, "PSCD")
    out["psc_a"] = _pick_num(raw, "PSCA")
    out["avgc_h"] = _pick_num(raw, "AvgCH")
    out["avgc_d"] = _pick_num(raw, "AvgCD")
    out["avgc_a"] = _pick_num(raw, "AvgCA")
    for col in ODDS_COLUMNS:
        if col not in out.columns:
            out[col] = np.nan
    valid = (
        out["date"].notna() & out["home_team"].notna() & out["away_team"].notna()
        & out["home_goals"].notna() & out["away_goals"].notna()
    )
    out = out.loc[valid].copy()
    out["home_goals"] = out["home_goals"].astype(int)
    out["away_goals"] = out["away_goals"].astype(int)
    out["home_team"] = out["home_team"].astype(str)
    out["away_team"] = out["away_team"].astype(str)
    derived = np.where(out["home_goals"] > out["away_goals"], "H",
                       np.where(out["home_goals"] < out["away_goals"], "A", "D"))
    out["result"] = out["result"].where(out["result"].isin(["H", "D", "A"]), pd.Series(derived, index=out.index)).astype(str)
    out = _finalize_ids(out, "J1")
    return out[CANONICAL_COLUMNS]


def fetch_raw(force: bool = False) -> Path:
    """Ensure the football-odds-mirror repository is available locally (shallow clone)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    repo_dir = RAW_DIR / "football-odds-mirror"
    if not (repo_dir / ".git").exists():
        subprocess.run(["git", "clone", "--depth", "1", "--quiet", MIRROR_REPO, str(repo_dir)], check=True)
    elif force:
        subprocess.run(["git", "-C", str(repo_dir), "fetch", "--depth", "1", "--quiet", "origin", "main"], check=True)
        subprocess.run(["git", "-C", str(repo_dir), "reset", "--hard", "--quiet", "origin/main"], check=True)
    commit = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    manifest = {
        "source": MIRROR_REPO,
        "commit": commit,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    (RAW_DIR / "mirror_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return repo_dir


def build_match_dataset(raw_dir: Path | None = None) -> pd.DataFrame:
    root = (raw_dir or RAW_DIR) / "football-odds-mirror" / "data"
    parts = []
    for league, info in LEAGUES.items():
        for code, label in SEASON_LABELS.items():
            path = root / info["dir"] / f"season-{code}.csv"
            if not path.exists():
                raise FileNotFoundError(f"Missing raw file: {path}. Run fetch_raw() first.")
            parts.append(parse_mirror_csv(path.read_bytes(), league, code))
    df = pd.concat(parts, ignore_index=True)
    df = df.sort_values(["date", "league"], kind="mergesort").reset_index(drop=True)
    if len(df) < 10_000:
        raise ValueError(f"Unexpectedly small dataset: {len(df)} rows")
    if not df["match_id"].is_unique:
        raise ValueError("Duplicate match_id values in dataset")
    return df


def build_j1_dataset(raw_dir: Path | None = None) -> pd.DataFrame:
    path = (raw_dir or RAW_DIR) / "football-odds-mirror" / "data" / "japan" / "all-seasons.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing raw file: {path}. Run fetch_raw() first.")
    df = parse_j1_csv(path.read_bytes())
    return df.sort_values("date", kind="mergesort").reset_index(drop=True)


def ensure_datasets(force: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build processed datasets if missing (fetching raw data when necessary)."""
    matches_path = PROCESSED_DIR / "matches.csv"
    j1_path = PROCESSED_DIR / "j1_matches.csv"
    if force or not matches_path.exists() or not j1_path.exists():
        fetch_raw(force=force)
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        matches = build_match_dataset()
        j1 = build_j1_dataset()
        matches.to_csv(matches_path, index=False)
        j1.to_csv(j1_path, index=False)
    return pd.read_csv(matches_path, parse_dates=["date"]), pd.read_csv(j1_path, parse_dates=["date"])


if __name__ == "__main__":
    m, j = ensure_datasets(force=False)
    print(f"matches={len(m)} seasons={sorted(m['season'].unique())} leagues={sorted(m['league'].unique())}")
    print(f"j1={len(j)} seasons={sorted(j['season'].unique())}")
