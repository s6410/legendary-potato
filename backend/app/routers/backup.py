"""Säkerhetskopiering av databasen: ladda ner via webbläsaren eller spara till vald mapp."""
from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db.models import Setting
from ..deps import get_db

router = APIRouter(prefix="/backup", tags=["backup"])


def _backup_filename() -> str:
    return f"kassaboken-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"


def _vacuum_into(db: Session, target: Path) -> None:
    """Skriv en konsistent ögonblicksbild av databasen till `target`.

    VACUUM INTO ger en komplett, komprimerad kopia som är säker även när
    databasen körs i WAL-läge, och kopian är en vanlig SQLite-fil som kan
    läggas tillbaka som kassaboken.db vid återställning.
    """
    if target.exists():
        raise HTTPException(409, f"Filen finns redan: {target}")
    engine = db.get_bind()
    # VACUUM kan inte köras inuti en transaktion — gå via en rå DBAPI-anslutning.
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        try:
            cur.execute("VACUUM INTO ?", (str(target),))
        finally:
            cur.close()
    finally:
        raw.close()


def _set_setting(db: Session, key: str, value: str) -> None:
    setting = db.get(Setting, key)
    if setting:
        setting.value = value
    else:
        db.add(Setting(key=key, value=value))


def _db_path(db: Session) -> Path | None:
    database = db.get_bind().url.database
    if not database or database == ":memory:":
        return None
    return Path(database)


@router.get("/info")
def backup_info(db: Session = Depends(get_db)) -> dict:
    path = _db_path(db)
    last_at = db.get(Setting, "backup_last_at")
    last_path = db.get(Setting, "backup_last_path")
    directory = db.get(Setting, "backup_directory")
    return {
        "db_path": str(path) if path else None,
        "db_size_bytes": path.stat().st_size if path and path.exists() else None,
        "last_backup_at": last_at.value if last_at else None,
        "last_backup_path": last_path.value if last_path else None,
        "backup_directory": directory.value if directory else None,
    }


@router.get("/download")
def download_backup(background: BackgroundTasks, db: Session = Depends(get_db)) -> FileResponse:
    """Ladda ner en säkerhetskopia — webbläsarens spara-dialog väljer plats."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="kassaboken-backup-"))
    filename = _backup_filename()
    target = tmp_dir / filename
    _vacuum_into(db, target)

    _set_setting(db, "backup_last_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    _set_setting(db, "backup_last_path", filename)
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


@router.post("")
def backup_to_directory(body: BackupRequest, db: Session = Depends(get_db)) -> dict:
    """Spara en säkerhetskopia till en vald mapp på datorn (t.ex. en molnsynkad mapp)."""
    raw_directory = body.directory.strip()
    if not raw_directory:
        raise HTTPException(422, "Ange en mapp")
    directory = Path(raw_directory).expanduser()

    db_path = _db_path(db)
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise HTTPException(422, f"Kunde inte skapa mappen: {exc}") from exc
    if db_path and directory.resolve() == db_path.parent.resolve():
        raise HTTPException(422, "Välj en annan mapp än databasens egen — annars skyddar kopian inte mot diskfel.")

    target = directory / _backup_filename()
    try:
        _vacuum_into(db, target)
    except HTTPException:
        raise
    except Exception as exc:  # sqlite3.OperationalError vid t.ex. skrivskyddad mapp
        raise HTTPException(422, f"Säkerhetskopieringen misslyckades: {exc}") from exc

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _set_setting(db, "backup_directory", str(directory))
    _set_setting(db, "backup_last_at", now)
    _set_setting(db, "backup_last_path", str(target))
    db.commit()

    return {
        "ok": True,
        "path": str(target),
        "size_bytes": target.stat().st_size,
        "backed_up_at": now,
    }
