"""Säkerhetskopiering av databasen — delas av backup-routern och importflödet."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..db.models import Setting

DIRECTORY_KEY = "backup_directory"
AUTO_KEY = "backup_after_import"
LAST_AT_KEY = "backup_last_at"
LAST_PATH_KEY = "backup_last_path"
LAST_KIND_KEY = "backup_last_kind"

_FALSEY = {"", "0", "false", "no", "off", "nej", "av"}


def get_setting(db: Session, key: str) -> str | None:
    setting = db.get(Setting, key)
    return setting.value if setting else None


def set_setting(db: Session, key: str, value: str) -> None:
    setting = db.get(Setting, key)
    if setting:
        setting.value = value
    else:
        db.add(Setting(key=key, value=value))


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def backup_filename(now: datetime | None = None) -> str:
    return f"kassaboken-backup-{(now or datetime.now()).strftime('%Y%m%d-%H%M%S')}.db"


def unique_target(directory: Path) -> Path:
    """Ledigt filnamn i mappen — två kopior samma sekund får inte krocka."""
    name = backup_filename()
    target = directory / name
    suffix = 2
    while target.exists():
        target = directory / f"{name[:-3]}-{suffix}.db"
        suffix += 1
    return target


def db_path(db: Session) -> Path | None:
    database = db.get_bind().url.database
    if not database or database == ":memory:":
        return None
    return Path(database)


def vacuum_into(db: Session, target: Path) -> None:
    """Skriv en konsistent ögonblicksbild av databasen till `target`.

    VACUUM INTO ger en komplett, komprimerad kopia som är säker även när
    databasen körs i WAL-läge, och kopian är en vanlig SQLite-fil som kan
    läggas tillbaka som kassaboken.db vid återställning.
    """
    if target.exists():
        raise FileExistsError(f"Filen finns redan: {target}")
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


def check_directory(db: Session, directory: Path) -> None:
    """Vägra mappar som inte går att skriva till eller inte skyddar mot diskfel."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"Kunde inte skapa mappen: {exc}") from exc
    own = db_path(db)
    if own and directory.resolve() == own.parent.resolve():
        raise ValueError(
            "Välj en annan mapp än databasens egen — annars skyddar kopian inte mot diskfel."
        )


def write_backup(db: Session, directory: Path, kind: str = "manual") -> dict:
    """Skriv en kopia i mappen och notera den i inställningarna (utan commit)."""
    check_directory(db, directory)
    target = unique_target(directory)
    vacuum_into(db, target)

    now = now_stamp()
    set_setting(db, DIRECTORY_KEY, str(directory))
    set_setting(db, LAST_AT_KEY, now)
    set_setting(db, LAST_PATH_KEY, str(target))
    set_setting(db, LAST_KIND_KEY, kind)
    return {
        "ok": True,
        "path": str(target),
        "size_bytes": target.stat().st_size,
        "backed_up_at": now,
        "kind": kind,
    }


def auto_backup_enabled(db: Session) -> bool:
    """Automatiken är på som standard — mappen är redan ett aktivt val."""
    raw = get_setting(db, AUTO_KEY)
    if raw is None:
        return True
    return raw.strip().lower() not in _FALSEY


def set_auto_backup(db: Session, enabled: bool) -> None:
    set_setting(db, AUTO_KEY, "1" if enabled else "0")


def configured_directory(db: Session) -> Path | None:
    raw = (get_setting(db, DIRECTORY_KEY) or "").strip()
    return Path(raw).expanduser() if raw else None


def auto_backup_after_import(db: Session) -> dict | None:
    """Säkerhetskopiera till den valda mappen direkt efter en import.

    Anropas när importens rader redan är committade, så att kopian innehåller
    dem. Returnerar None när ingen mapp är vald eller automatiken är avstängd.
    Ett misslyckande får aldrig fälla själva importen — det rapporteras i
    svaret istället, så att den som importerar ser att kopian uteblev.
    """
    directory = configured_directory(db)
    if directory is None or not auto_backup_enabled(db):
        return None
    try:
        return write_backup(db, directory, kind="import")
    except Exception as exc:  # trasig mapp, full disk, borttagen molnmapp …
        db.rollback()
        return {"ok": False, "error": str(exc), "directory": str(directory)}
