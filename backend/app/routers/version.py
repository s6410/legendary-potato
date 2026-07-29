"""Versionsinformation: vad som körs, vad som är byggt och om något är föråldrat.

Syftet är att man aldrig ska behöva undra om sidan visar gammal kod. Tre lägen
kan upptäckas:

* `frontend_stale`  — källkoden är nyare än `frontend/dist` → kör om bygget.
* `backend_stale`   — backend-källkoden är nyare än den startade processen → starta om.
* (i webbläsaren)   — det inbakade byggnumret skiljer sig från det som ligger i
  dist → hårduppdatera sidan, webbläsaren visar en cachad bundle.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from fastapi import APIRouter

from ..paths import BACKEND_DIR, FRONTEND_DIR, FRONTEND_DIST, REPO_ROOT

router = APIRouter(prefix="/version", tags=["version"])

# Processens starttid: allt i backend som ändrats efter detta körs inte ännu.
PROCESS_STARTED_AT = time.time()

# Källor som påverkar frontend-bygget.
FRONTEND_SOURCES = ("src", "index.html", "package.json", "package-lock.json", "vite.config.ts")


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _newest_mtime(paths) -> float:
    newest = 0.0
    for path in paths:
        if path.is_file():
            newest = max(newest, path.stat().st_mtime)
        elif path.is_dir():
            for child in path.rglob("*"):
                if child.is_file() and "__pycache__" not in child.parts:
                    newest = max(newest, child.stat().st_mtime)
    return newest


def _built_info() -> dict | None:
    """Stämpeln som `npm run build` skrev till dist/."""
    info_file = FRONTEND_DIST / "build-info.json"
    if not info_file.is_file():
        return None
    try:
        return json.loads(info_file.read_text(encoding="utf-8"))
    except ValueError:
        return None


def _frontend_state() -> tuple[bool, float | None]:
    """(är bygget föråldrat, tidpunkt då källkoden senast ändrades)"""
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        return True, None
    source_mtime = _newest_mtime(FRONTEND_DIR / name for name in FRONTEND_SOURCES)
    return source_mtime > index.stat().st_mtime, source_mtime or None


def _backend_state() -> tuple[bool, float | None]:
    source_mtime = _newest_mtime([BACKEND_DIR / "app", REPO_ROOT / "run.py"])
    return source_mtime > PROCESS_STARTED_AT, source_mtime or None


def _iso(ts: float | None) -> str | None:
    if not ts:
        return None
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


@router.get("")
def get_version() -> dict:
    commit_count = _git("rev-list", "--count", "HEAD")
    frontend_stale, frontend_source_mtime = _frontend_state()
    backend_stale, backend_source_mtime = _backend_state()
    return {
        "source": {
            # Byggnumret räknas upp automatiskt: en commit = ett nytt nummer.
            "build": int(commit_count) if commit_count.isdigit() else None,
            "commit": _git("rev-parse", "--short", "HEAD") or None,
            "dirty": bool(_git("status", "--porcelain")),
        },
        "frontend": _built_info(),
        "frontend_stale": frontend_stale,
        "frontend_source_changed_at": _iso(frontend_source_mtime),
        "backend_stale": backend_stale,
        "backend_source_changed_at": _iso(backend_source_mtime),
        "backend_started_at": _iso(PROCESS_STARTED_AT),
    }
