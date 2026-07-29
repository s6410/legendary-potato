"""Säkerhetskopiering av databasen och Era-export av transaktioner."""
from __future__ import annotations

import csv
import io
import sqlite3
from pathlib import Path

from app.db.models import Account, Category, ImportBatch, ImportFormatProfile, Transaction
from app.services import backup as backup_service
from app.services.normalize import normalize_description

FIXTURES = Path(__file__).parent / "fixtures"


def make_swedbank_profile(client) -> int:
    """Konto + importprofil för swedbank.csv via API:t — som en riktig första import."""
    account_id = client.post("/api/accounts", json={"name": "Lönekonto"}).json()["id"]
    data = (FIXTURES / "swedbank.csv").read_bytes()
    insp = client.post(
        "/api/import/inspect", files={"file": ("swedbank.csv", data)}
    ).json()["inspection"]
    res = client.post(
        "/api/import/profiles",
        json={
            "fingerprint": insp["fingerprint"],
            "name": "Swedbank",
            "file_type": insp["file_type"],
            "column_mapping": insp["suggested_mapping"],
            "default_account_id": account_id,
            "delimiter": insp["delimiter"],
            "encoding": insp["encoding"],
            "decimal_separator": insp["suggested_decimal_separator"],
            "thousands_separator": insp["suggested_thousands_separator"],
            "date_format": insp["suggested_date_format"],
            "header_row_index": insp["header_row_index"],
            "invert_sign": insp["suggested_invert_sign"],
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _seed(db, n_txns=2):
    a = Account(name="Lönekonto")
    db.add(a)
    db.flush()
    p = ImportFormatProfile(fingerprint="fp", name="P", file_type="csv", column_mapping="{}")
    db.add(p)
    db.flush()
    b = ImportBatch(account_id=a.id, profile_id=p.id)
    db.add(b)
    db.flush()
    cat = Category(name="Mat", kind="expense")
    db.add(cat)
    db.flush()
    txns = []
    for i in range(n_txns):
        desc = f"ICA SUPERMARKET {i}"
        t = Transaction(
            account_id=a.id,
            batch_id=b.id,
            booked_date=f"2026-06-{10 + i:02d}",
            amount_ore=-12345 - i,
            description_raw=desc,
            description_norm=normalize_description(desc),
            category_id=cat.id if i == 0 else None,
            note="veckohandling" if i == 0 else None,
            member="Anna" if i == 0 else None,
            dedup_hash=f"seed-{i}",
        )
        db.add(t)
        txns.append(t)
    db.commit()
    return txns


class TestBackup:
    def test_info_reports_db_and_no_backup_yet(self, client):
        info = client.get("/api/backup/info").json()
        assert info["db_path"].endswith("test.db")
        assert info["last_backup_at"] is None

    def test_backup_to_directory_creates_valid_sqlite_copy(self, client, db, tmp_path):
        _seed(db)
        target_dir = tmp_path / "backups"
        res = client.post("/api/backup", json={"directory": str(target_dir)})
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True
        assert body["size_bytes"] > 0

        # kopian är en fullständig, läsbar SQLite-databas med samma data
        conn = sqlite3.connect(body["path"])
        assert conn.execute("SELECT count(*) FROM transactions").fetchone()[0] == 2
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        conn.close()

        info = client.get("/api/backup/info").json()
        assert info["last_backup_at"] is not None
        assert info["backup_directory"] == str(target_dir)
        assert info["last_backup_path"] == body["path"]

    def test_empty_or_whitespace_directory_rejected(self, client):
        for directory in ("", "   "):
            res = client.post("/api/backup", json={"directory": directory})
            assert res.status_code == 422, directory

    def test_backup_to_db_own_directory_rejected(self, client, db):
        db_dir = str(client.get("/api/backup/info").json()["db_path"]).rsplit("/", 1)[0]
        res = client.post("/api/backup", json={"directory": db_dir})
        assert res.status_code == 422

    def test_download_returns_sqlite_file(self, client, db, tmp_path):
        _seed(db)
        res = client.get("/api/backup/download")
        assert res.status_code == 200
        assert "kassaboken-backup-" in res.headers["content-disposition"]
        assert res.content[:16] == b"SQLite format 3\x00"
        # nedladdningen är en öppningsbar databas
        f = tmp_path / "downloaded.db"
        f.write_bytes(res.content)
        conn = sqlite3.connect(f)
        assert conn.execute("SELECT count(*) FROM transactions").fetchone()[0] == 2
        conn.close()


class TestAutoBackupAfterImport:
    """Efter varje import tas en kopia till den mapp som redan är vald."""

    def _import(self, client, profile_id: int):
        data = (FIXTURES / "swedbank.csv").read_bytes()
        res = client.post(
            "/api/import/commit",
            files={"file": ("swedbank.csv", data)},
            data={"profile_id": str(profile_id)},
        )
        assert res.status_code == 201, res.text
        return res.json()

    def test_no_directory_set_means_no_backup(self, client):
        profile_id = make_swedbank_profile(client)
        assert self._import(client, profile_id)["backup"] is None

    def test_import_backs_up_to_configured_directory(self, client, tmp_path):
        target_dir = tmp_path / "dropbox"
        client.post("/api/backup", json={"directory": str(target_dir)})
        profile_id = make_swedbank_profile(client)

        body = self._import(client, profile_id)
        backup = body["backup"]
        assert backup["ok"] is True
        assert backup["kind"] == "import"
        assert Path(backup["path"]).parent == target_dir

        # kopian innehåller raderna från importen som just kördes
        conn = sqlite3.connect(backup["path"])
        assert conn.execute("SELECT count(*) FROM transactions").fetchone()[0] == body["inserted"]
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        conn.close()

        info = client.get("/api/backup/info").json()
        assert info["last_backup_path"] == backup["path"]
        assert info["last_backup_kind"] == "import"

    def test_second_import_same_second_gets_its_own_file(self, client, tmp_path):
        target_dir = tmp_path / "dropbox"
        client.post("/api/backup", json={"directory": str(target_dir)})
        profile_id = make_swedbank_profile(client)

        first = self._import(client, profile_id)["backup"]["path"]
        # samma fil igen: allt är dubbletter, men kopian ska ändå tas och inte krocka
        second = self._import(client, profile_id)["backup"]["path"]
        assert first != second
        assert len(list(target_dir.glob("kassaboken-backup-*.db"))) == 3  # + den manuella

    def test_can_be_switched_off(self, client, tmp_path):
        client.post("/api/backup", json={"directory": str(tmp_path / "dropbox")})
        res = client.put("/api/backup/after-import", json={"enabled": False})
        assert res.status_code == 200
        assert client.get("/api/backup/info").json()["backup_after_import"] is False

        profile_id = make_swedbank_profile(client)
        assert self._import(client, profile_id)["backup"] is None

        client.put("/api/backup/after-import", json={"enabled": True})
        assert client.get("/api/backup/info").json()["backup_after_import"] is True

    def test_failed_backup_does_not_fail_the_import(self, client, tmp_path, monkeypatch):
        client.post("/api/backup", json={"directory": str(tmp_path / "dropbox")})
        profile_id = make_swedbank_profile(client)

        def _boom(*_args, **_kwargs):
            raise OSError("disken är full")

        monkeypatch.setattr(backup_service, "vacuum_into", _boom)
        body = self._import(client, profile_id)

        assert body["inserted"] == 4  # importen gick igenom …
        assert body["backup"]["ok"] is False  # … men kopian uteblev, och det syns
        assert "disken är full" in body["backup"]["error"]
        assert client.get("/api/transactions").json()["total"] == 4


class TestEraExport:
    def test_csv_has_monarch_header_and_values(self, client, db):
        _seed(db)
        res = client.get("/api/transactions/export-era.csv")
        assert res.status_code == 200
        text = res.content.decode("utf-8")
        assert not text.startswith("﻿")  # ingen BOM — rubrikraden måste matcha exakt
        rows = list(csv.reader(io.StringIO(text)))
        assert rows[0] == [
            "Date", "Merchant", "Category", "Account",
            "Original Statement", "Notes", "Amount", "Tags",
        ]
        assert len(rows) == 3
        first = dict(zip(rows[0], rows[1]))
        assert first["Date"] == "2026-06-10"
        assert first["Amount"] == "-123.45"  # punktdecimal, utgift negativ
        assert first["Category"] == "Mat"
        assert first["Account"] == "Lönekonto"
        assert first["Original Statement"] == "ICA SUPERMARKET 0"
        assert first["Notes"] == "veckohandling"
        assert first["Tags"] == "Anna"
        # okategoriserad rad har tom kategori
        second = dict(zip(rows[0], rows[2]))
        assert second["Category"] == ""

    def test_csv_sorted_oldest_first(self, client, db):
        _seed(db, n_txns=3)
        text = client.get("/api/transactions/export-era.csv").content.decode("utf-8")
        dates = [r.split(",")[0] for r in text.strip().splitlines()[1:]]
        assert dates == sorted(dates)

    def test_xlsx_export(self, client, db):
        from openpyxl import load_workbook

        _seed(db)
        res = client.get("/api/transactions/export-era.xlsx")
        assert res.status_code == 200
        wb = load_workbook(io.BytesIO(res.content))
        ws = wb.active
        rows = list(ws.values)
        assert list(rows[0]) == [
            "Date", "Merchant", "Category", "Account",
            "Original Statement", "Notes", "Amount", "Tags",
        ]
        assert len(rows) == 3
        assert rows[1][6] == -123.45  # beloppet är ett tal i Excel
