"""In-play parameter estimation, latency benchmarks and ops artifact refresh."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from .config import ARTIFACTS_DIR
from .live import InPlayEngine, estimate_inplay_params
from .pipeline import write_json


def _event_time(event: dict) -> float:
    return float(event["minute"]) + float(event.get("second", 0)) / 60.0


def benchmark_inplay(replays: list[dict], params: dict, repeats: int = 3) -> dict:
    """Measure in-process repricing latency across every replay timeline."""
    times: list[float] = []
    for replay in replays:
        for _ in range(repeats):
            engine = InPlayEngine(replay["baseline"], params=params or None)
            events = replay["events"]
            for ev in events:
                if ev["type"] == "kickoff":
                    engine.apply_event("kickoff", minute=ev["minute"], second=ev.get("second", 0))
            times.append(engine.repricing_ms)
            idx = 1 + sum(1 for e in events if e["type"] == "kickoff")
            for minute in range(1, 91):
                if minute < 90 and engine.status != "fulltime":
                    engine.advance(minute)
                while idx < len(events) and (_event_time(events[idx]) <= minute + 1e-9 or minute == 90):
                    ev = events[idx]
                    engine.apply_event(
                        ev["type"], team=ev.get("team"), minute=ev["minute"], second=ev.get("second", 0),
                        player=ev.get("player"), detail=ev.get("detail"),
                    )
                    times.append(engine.repricing_ms)
                    idx += 1
                times.append(engine.repricing_ms)
    arr = np.array(times, dtype=float)
    p50, p95, p99 = np.percentile(arr, [50, 95, 99])
    return {
        "scenario": "in-process repricing across replay timelines: match-minute ticks + critical events",
        "replays": len(replays), "repeats": repeats, "n_ticks": int(len(arr)),
        "p50_ms": round(float(p50), 4), "p95_ms": round(float(p95), 4),
        "p99_ms": round(float(p99), 4), "mean_ms": round(float(arr.mean()), 4),
        "max_ms": round(float(arr.max()), 4), "target_p99_ms": 50.0,
        "meets_target": bool(p99 < 50.0),
        "note": "Measured in-process on the host CPU; network and cold-start latency are excluded.",
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def refresh_ops_artifacts(artifacts_dir: Path | None = None, features=None) -> dict:
    from .pipeline import load_feature_frames

    root = Path(artifacts_dir or ARTIFACTS_DIR)
    if features is None:
        features, _ = load_feature_frames()
    params = estimate_inplay_params(features)
    write_json(root / "inplay_params.json", params)
    replays_path = root / "replays.json"
    replays = json.loads(replays_path.read_text(encoding="utf-8")) if replays_path.exists() else []
    benchmark = benchmark_inplay(replays, params) if replays else {}
    write_json(root / "benchmark.json", benchmark)
    monitoring_path = root / "monitoring.json"
    if monitoring_path.exists():
        monitoring = json.loads(monitoring_path.read_text(encoding="utf-8"))
        monitoring["latency_benchmark"] = benchmark
        monitoring["replays_count"] = len(replays)
        write_json(monitoring_path, monitoring)
    return {"inplay_params": params, "benchmark": benchmark}


if __name__ == "__main__":
    result = refresh_ops_artifacts()
    print(json.dumps({"params": result["inplay_params"], "benchmark": result["benchmark"]}, indent=2))
