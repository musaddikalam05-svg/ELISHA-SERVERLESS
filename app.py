"""
ELISHA · Hugging Face Spaces Entrypoint (Gradio SDK -> Port 7860)
=================================================================
- Automatically binds render_start.py supervisor to port 7860 (HF default)
- Raises Render's 512 MB OOM watchdog thresholds for HF's 16 GB RAM
- Keeps /tg-webhook, /edge-sync-cfg, /healthz, and MiniApp routes 100% native
"""
import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Hugging Face Spaces routes HTTP traffic to PORT 7860
os.environ["PORT"] = os.environ.get("PORT", "7860") or "7860"

# HF provides 16 GB RAM — prevent Render's 512 MB watchdog from soft-restarting early
os.environ.setdefault("RENDER_RAM_RELIEF_MB", "4096")
os.environ.setdefault("RENDER_SOFT_RAM_RESTART_MB", "6144")

# Ensure unbuffered logs in HF Spaces Logs tab
os.environ.setdefault("PYTHONUNBUFFERED", "1")

if __name__ == "__main__":
    print(
        f"🚀 ELISHA Hugging Face Spaces Boot -> PORT={os.environ['PORT']} "
        f"(RAM thresholds: {os.environ['RENDER_RAM_RELIEF_MB']}MB / {os.environ['RENDER_SOFT_RAM_RESTART_MB']}MB)",
        flush=True,
    )
    runpy.run_path(str(ROOT / "render_start.py"), run_name="__main__")
