"""Versionsinformation och upptäckt av föråldrat bygge."""
from __future__ import annotations

import json
import time

from app.routers import version as version_router


def test_version_endpoint_reports_source_and_state(client):
    body = client.get("/api/version").json()
    assert set(body) >= {
        "source", "frontend", "frontend_stale", "backend_stale", "backend_started_at",
    }
    # repot är ett git-repo i testmiljön → byggnumret är commit-antalet
    assert body["source"]["build"] is None or body["source"]["build"] > 0


def test_frontend_stale_when_dist_missing(client, monkeypatch, tmp_path):
    monkeypatch.setattr(version_router, "FRONTEND_DIST", tmp_path / "saknas")
    body = client.get("/api/version").json()
    assert body["frontend_stale"] is True
    assert body["frontend"] is None


def test_fresh_build_is_not_stale(client, monkeypatch, tmp_path):
    src = tmp_path / "frontend"
    (src / "src").mkdir(parents=True)
    (src / "src" / "App.tsx").write_text("//", encoding="utf-8")
    dist = src / "dist"
    dist.mkdir()
    info = {
        "version": "0.1.0", "build": 42, "commit": "abc1234",
        "dirty": False, "built_at": "2026-07-29T10:00:00.000Z",
    }
    (dist / "build-info.json").write_text(json.dumps(info), encoding="utf-8")
    # bygget skrivs efter källkoden
    time.sleep(0.01)
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")

    monkeypatch.setattr(version_router, "FRONTEND_DIR", src)
    monkeypatch.setattr(version_router, "FRONTEND_DIST", dist)

    body = client.get("/api/version").json()
    assert body["frontend_stale"] is False
    assert body["frontend"]["build"] == 42


def test_stale_when_source_newer_than_build(client, monkeypatch, tmp_path):
    src = tmp_path / "frontend"
    (src / "src").mkdir(parents=True)
    dist = src / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    # källkoden ändras efter bygget → måste byggas om
    time.sleep(0.01)
    (src / "src" / "App.tsx").write_text("// ny kod", encoding="utf-8")

    monkeypatch.setattr(version_router, "FRONTEND_DIR", src)
    monkeypatch.setattr(version_router, "FRONTEND_DIST", dist)

    body = client.get("/api/version").json()
    assert body["frontend_stale"] is True
    assert body["frontend_source_changed_at"] is not None


def test_backend_stale_when_source_changed_after_start(client, monkeypatch):
    # processen "startade" långt före all källkod → omstart behövs
    monkeypatch.setattr(version_router, "PROCESS_STARTED_AT", 0.0)
    assert client.get("/api/version").json()["backend_stale"] is True


def test_backend_not_stale_when_started_after_changes(client, monkeypatch):
    monkeypatch.setattr(version_router, "PROCESS_STARTED_AT", time.time() + 60)
    assert client.get("/api/version").json()["backend_stale"] is False
