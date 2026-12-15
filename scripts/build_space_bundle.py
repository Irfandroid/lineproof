"""Build the self-contained runtime bundle for the Hugging Face Gradio-SDK Space.

Creates ``hf_space/bundle.zip`` containing the Python source, serving artifacts and
built frontend. Excludes training-only model binaries (joblib) and raw data.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "hf_space" / "bundle.zip"
RUNTIME_ARTIFACTS = [
    "matches.json", "backtest.json", "xg.json", "monitoring.json", "replays.json",
    "benchmark.json", "inplay_params.json", "registry/index.json",
]


def main() -> None:
    dist = ROOT / "frontend" / "dist"
    if not (dist / "index.html").exists():
        raise SystemExit("frontend/dist missing. Run `npm run build` in frontend/ first.")
    out = ROOT / "hf_space" / "bundle.zip"
    count = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted((ROOT / "src" / "lineproof").glob("*.py")):
            z.write(path, f"src/lineproof/{path.name}")
            count += 1
        for rel in RUNTIME_ARTIFACTS:
            path = ROOT / "artifacts" / rel
            if not path.exists():
                raise SystemExit(f"Missing artifact: {path}")
            z.write(path, f"artifacts/{rel}")
            count += 1
        for path in sorted(dist.rglob("*")):
            if path.is_file():
                z.write(path, f"frontend/dist/{path.relative_to(dist).as_posix()}")
                count += 1
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size / 1024:.1f} KiB, {count} files)")


if __name__ == "__main__":
    main()
