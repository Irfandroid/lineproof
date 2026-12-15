"""File-based model registry and promotion gates."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evaluate_promotion(
    candidate: dict,
    champion: dict | None,
    max_ece: float = 0.06,
    ece_slack: float = 0.015,
) -> dict:
    """Promote when validation log loss does not regress and calibration stays bounded."""
    reasons: list[str] = []
    cand = candidate.get("metrics", {})
    if champion is None:
        return {"promote": True, "reasons": ["no incumbent champion"]}
    champ = champion.get("metrics", {})
    cand_ll, champ_ll = cand.get("log_loss"), champ.get("log_loss")
    cand_ece, champ_ece = cand.get("ece"), champ.get("ece")
    if cand_ll is None or champ_ll is None:
        reasons.append("missing log_loss metric")
    elif cand_ll > champ_ll + 1e-9:
        reasons.append(f"log_loss regressed ({cand_ll:.5f} > {champ_ll:.5f})")
    if cand_ece is None or champ_ece is None:
        reasons.append("missing ece metric")
    elif cand_ece > max(max_ece, champ_ece + ece_slack):
        reasons.append(f"ece too high ({cand_ece:.4f})")
    return {"promote": not reasons, "reasons": reasons or ["meets promotion gate"]}


def write_registry(index_path: str | Path, candidate: dict, status: str = "champion") -> dict:
    path = Path(index_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = {"models": []}
    now = datetime.now(timezone.utc).isoformat()
    existing_models = data.get("models", [])
    existing_same = next((m for m in existing_models if m.get("version") == candidate.get("version")), None)
    # A failed revalidation of the incumbent version must never demote the champion.
    if status != "champion" and existing_same is not None and existing_same.get("status") == "champion":
        existing_same["last_revalidation"] = {
            "checked_at": now,
            "metrics": candidate.get("metrics"),
            "gate": candidate.get("gate"),
        }
        data["updated_at"] = now
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return data
    models = [m for m in existing_models if m.get("version") != candidate.get("version")]
    if status == "champion":
        for model in models:
            if model.get("status") == "champion":
                model["status"] = "archived"
    entry = dict(candidate)
    entry["status"] = status
    entry["registered_at"] = now
    models.append(entry)
    data["models"] = models
    data["updated_at"] = now
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data
