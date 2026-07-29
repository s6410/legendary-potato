"""Säkerhetskopiering av databasen: ladda ner via webbläsaren eller spara till vald mapp."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..deps import get_db
from ..services import backup as backup_service

router = APIRouter(prefix="/backup", tags=["backup"])


@router.get("/info")
def backup_info(db: Session = Depends(get_db)) -> dict:
    path = backup_service.db_path(db)
    return {
        "db_path": str(path) if path else None,
        "db_size_bytes": path.stat().st_size if path and path.exists() else None,
        "last_backup_at": backup_service.get_setting(db, backup_service.LAST_AT_KEY),
        "last_backup_path": backup_service.get_setting(db, backup_service.LAST_PATH_KEY),
        "last_backup_kind": backup_service.get_setting(db, backup_service.LAST_KIND_KEY),
        "backup_directory": backup_service.get_setting(db, backup_service.DIRECTORY_KEY),
        "backup_after_import": backup_service.auto_backup_enabled(db),
    }


@router.get("/download")
def download_backup(background: BackgroundTasks, db: Session = Depends(get_db)) -> FileResponse:
    """Ladda ner en säkerhetskopia — webbläsarens spara-dialog väljer plats."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="kassaboken-backup-"))
    filename = backup_service.backup_filename()
    target = tmp_dir / filename
    backup_service.vacuum_into(db, target)

    backup_service.set_setting(db, backup_service.LAST_AT_KEY, backup_service.now_stamp())
    backup_service.set_setting(db, backup_service.LAST_PATH_KEY, filename)
    backup_service.set_setting(db, backup_service.LAST_KIND_KEY, "download")
    db.commit()

    def _cleanup() -> None:
        try:
            os.remove(target)
            os.rmdir(tmp_dir)
        except OSError:
            pass

    background.add_task(_cleanup)
    return FileResponse(
        target,
        media_type="application/octet-stream",
        filename=filename,
    )


class BackupRequest(BaseModel):
    directory: str
    after_import: bool | None = None


@router.post("")
def backup_to_directory(body: BackupRequest, db: Session = Depends(get_db)) -> dict:
    """Spara en säkerhetskopia till en vald mapp på datorn (t.ex. en molnsynkad mapp)."""
    raw_directory = body.directory.strip()
    if not raw_directory:
        raise HTTPException(422, "Ange en mapp")
    directory = Path(raw_directory).expanduser()

    try:
        result = backup_service.write_backup(db, directory)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:  # sqlite3.OperationalError vid t.ex. skrivskyddad mapp
        raise HTTPException(422, f"Säkerhetskopieringen misslyckades: {exc}") from exc

    if body.after_import is not None:
        backup_service.set_auto_backup(db, body.after_import)
    db.commit()
    return result


class AutoBackupRequest(BaseModel):
    enabled: bool


@router.put("/after-import")
def set_after_import(body: AutoBackupRequest, db: Session = Depends(get_db)) -> dict:
    """Slå på/av den automatiska kopian efter varje import."""
    backup_service.set_auto_backup(db, body.enabled)
    return {"backup_after_import": body.enabled}
