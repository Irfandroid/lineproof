---
title: LineProof
emoji: ⚽
colorFrom: green
colorTo: blue
sdk: gradio
app_file: app.py
pinned: false
license: mit
short_description: Calibrated football probabilities and live replay
---

# LineProof — research-only football pricing lab

This Space serves the FastAPI backend, REST/WebSocket live replay and built React SPA from a
pre-built runtime bundle (`bundle.zip`) using a thin `app.py` launcher.

- **Live app:** https://irfandroid-lineproof.hf.space
- **API docs:** https://irfandroid-lineproof.hf.space/docs
- **Source & documentation:** https://github.com/Irfandroid/lineproof

Research only. Not betting advice. No wagers accepted. Odds/results via football-data.co.uk
(GitHub mirror); event replays via StatsBomb Open Data.

> Deployment note: Hugging Face Docker Spaces are paid on this account, so the public Space
> runs on the free Gradio SDK runtime. The same single-container FastAPI + React app is
> packaged in the repository `Dockerfile` for Docker/Render use.
