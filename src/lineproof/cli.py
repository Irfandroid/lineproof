"""Command line entry point: ``lineproof <command>``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lineproof", description="LineProof pipeline and server")
    sub = parser.add_subparsers(dest="command", required=True)

    p_train = sub.add_parser("train", help="fetch data, run walk-forward backtest, write artifacts")
    p_train.add_argument("--force-features", action="store_true")
    p_train.add_argument("--skip-j1", action="store_true")
    p_train.add_argument("--version", default="lineproof-v1")

    sub.add_parser("xg", help="train and evaluate the StatsBomb shot xG model")
    sub.add_parser("replays", help="build Ligue 1 2022-23 replay fixtures")
    sub.add_parser("bench", help="estimate in-play parameters and benchmark latency")

    p_all = sub.add_parser("all", help="run train -> xg -> replays -> bench")
    p_all.add_argument("--force-features", action="store_true")
    p_all.add_argument("--skip-j1", action="store_true")

    p_serve = sub.add_parser("serve", help="run the FastAPI app")
    p_serve.add_argument("--host", default="0.0.0.0")
    p_serve.add_argument("--port", type=int, default=7860)

    args = parser.parse_args(argv)

    if args.command == "train":
        from .pipeline import run_training_pipeline

        run_training_pipeline(force_features=args.force_features, skip_j1=args.skip_j1, version=args.version)
    elif args.command == "xg":
        from .xg import run_xg_pipeline

        result = run_xg_pipeline()
        print(json.dumps({k: result[k] for k in ("n_shots", "n_matches", "metrics")}, indent=2))
    elif args.command == "replays":
        from .replays import prepare_replays

        prepare_replays()
    elif args.command == "bench":
        from .ops import refresh_ops_artifacts

        result = refresh_ops_artifacts()
        print(json.dumps(result["benchmark"], indent=2))
    elif args.command == "all":
        from .ops import refresh_ops_artifacts
        from .pipeline import run_training_pipeline
        from .replays import prepare_replays
        from .xg import run_xg_pipeline

        run_training_pipeline(force_features=args.force_features, skip_j1=args.skip_j1)
        run_xg_pipeline()
        prepare_replays()
        refresh_ops_artifacts()
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("lineproof.api:app", host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
