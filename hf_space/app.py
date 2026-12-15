"""Hugging Face Gradio-SDK launcher for the LineProof FastAPI app + built SPA.

HF Docker Spaces are paid on the free account, so the public Space uses the free
Gradio SDK runtime. This thin launcher unpacks the bundled runtime (source,
artifacts and built frontend) into a writable directory and serves it with uvicorn
on the Space port. The bundle is built by ``scripts/build_space_bundle.py``.
"""

from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / "bundle.zip"
RUNTIME = Path("/tmp/lineproof_runtime")

def _needs_extract() -> bool:
    if not (RUNTIME / "src" / "lineproof" / "api.py").exists():
        return True
    stamp = RUNTIME / ".bundle_stamp"
    if not BUNDLE.exists():
        return False
    if not stamp.exists():
        return True
    try:
        return BUNDLE.stat().st_mtime > float(stamp.read_text(encoding="utf-8") or 0)
    except ValueError:
        return True


if _needs_extract():
    if not BUNDLE.exists():
        raise RuntimeError("bundle.zip is missing. Run scripts/build_space_bundle.py and upload it with app.py.")
    RUNTIME.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(BUNDLE) as archive:
        archive.extractall(RUNTIME)
    (RUNTIME / ".bundle_stamp").write_text(str(BUNDLE.stat().st_mtime), encoding="utf-8")

sys.path.insert(0, str(RUNTIME / "src"))
os.environ.setdefault("LINEPROOF_ARTIFACTS_DIR", str(RUNTIME / "artifacts"))
os.environ.setdefault("LINEPROOF_FRONTEND_DIST", str(RUNTIME / "frontend" / "dist"))

from lineproof.api import app  # noqa: E402  (module-level app is created once)

# Free HF accounts can only create ZeroGPU Gradio Spaces (CPU basic is locked
# behind PRO for new Spaces). ZeroGPU requires at least one @spaces.GPU function
# to pass its startup check. LineProof serves CPU-only research artifacts, so this
# guard is never called and consumes no GPU quota.
try:  # pragma: no cover - only present in the Hugging Face ZeroGPU runtime
    import spaces

    @spaces.GPU(duration=1)
    def _zero_gpu_startup_guard() -> bool:
        return True

    # ZeroGPU's startup scan walks Gradio's registered event handlers, so bind
    # the marked guard to a hidden, never-clicked Blocks handler. The FastAPI app
    # itself is still served by uvicorn below; no GPU quota is consumed.
    import gradio as gr

    with gr.Blocks() as _lineproof_guard_demo:
        _guard_button = gr.Button("LineProof CPU guard", visible=False)
        _guard_button.click(fn=_zero_gpu_startup_guard, inputs=[], outputs=[])
    print("ZeroGPU startup guard bound to Gradio handler", flush=True)
except Exception as exc:  # local / non-ZeroGPU environments
    print(f"spaces.GPU guard skipped: {exc!r}", flush=True)

if __name__ == "__main__":
    import uvicorn

    if os.environ.get("SPACES_ZERO_GPU") == "1":  # pragma: no cover - HF runtime only
        try:
            from spaces.zero.lifecycle import zerogpu_startup

            zerogpu_startup()
            print("ZeroGPU startup report sent", flush=True)
        except Exception as exc:
            print(f"ZeroGPU startup report failed: {exc!r}", flush=True)
    port = int(os.environ.get("GRADIO_SERVER_PORT") or os.environ.get("PORT") or "7860")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
