"""Nettoförmögenhet: härledda banksaldon, manuella snapshots, lån och aggregering."""
from datetime import date

from app.db.models import Account, ImportBatch, ImportFormatProfile, Transaction
from app.services import net_worth as net_worth_service
from app.services.normalize import normalize_description


def _setup_account(db, name="Konto", kind="checking"):
    a = Account(name=name, kind=kind)
    db.add(a)
    db.flush()
    p = ImportFormatProfile(
        fingerprint=f"fp-{a.id}", name="P", file_type="csv", column_mapping="{}"
    )
    db.add(p)
    db.flush()
    b = ImportBatch(account_id=a.id, profile_id=p.id)
    db.add(b)
    db.flush()
    return a.id, b.id


def _seed_txn(db, account_id, batch_id, booked, amount, balance=None, i=[0]):
    i[0] += 1
    txn = Transaction(
        account_id=account_id,
        batch_id=batch_id,
        booked_date=booked,
        amount_ore=amount,
        description_raw="X",
        description_norm=normalize_description("X"),
        balance_ore=balance,
        dedup_hash=f"nw-{i[0]}",
        occurrence_index=0,
    )
    db.add(txn)
    db.flush()
    return txn


class TestDerivedBalance:
    def test_latest_balance_wins(self, db):
        acct, batch = _setup_account(db)
        _seed_txn(db, acct, batch, "2026-06-01", -10000, balance=500000)
        _seed_txn(db, acct, batch, "2026-06-15", -20000, balance=480000)
        found = net_worth_service.derived_bank_balance(db, acct, "2026-06-30")
        assert found == ("2026-06-15", 480000)

    def test_same_day_chain_heuristic(self, db):
        # två rader samma dag: 500000 -(20000)-> 480000. Sista raden i kedjan
        # är den vars saldo ingen annan rad kedjar vidare från.
        acct, batch = _setup_account(db)
        _seed_txn(db, acct, batch, "2026-06-15", -10000, balance=500000)
        _seed_txn(db, acct, batch, "2026-06-15", -20000, balance=480000)
        found = net_worth_service.derived_bank_balance(db, acct, "2026-06-30")
        assert found == ("2026-06-15", 480000)

    def test_no_balance_column(self, db):
        acct, batch = _setup_account(db)
        _seed_txn(db, acct, batch, "2026-06-01", -10000, balance=None)
        assert net_worth_service.derived_bank_balance(db, acct, "2026-06-30") is None

    def test_as_of_cutoff(self, db):
        acct, batch = _setup_account(db)
        _seed_txn(db, acct, batch, "2026-05-10", -10000, balance=300000)
        _seed_txn(db, acct, batch, "2026-06-15", -20000, balance=280000)
        found = net_worth_service.derived_bank_balance(db, acct, "2026-05-31")
        assert found == ("2026-05-10", 300000)


class TestManualSnapshots:
    def test_manual_fills_gap(self, db, client):
        acct, _ = _setup_account(db)
        db.commit()
        assert net_worth_service.bank_balance_at(db, acct, "2026-06-30") is None
        res = client.post(
            "/api/accounts/balances",
            json={"balance_date": "2026-06-30", "values": [{"account_id": acct, "balance_ore": 123400}]},
        )
        assert res.status_code == 201
        session = client.app.state.session_factory()
        try:
            assert net_worth_service.bank_balance_at(session, acct, "2026-06-30") == (123400, "manual")
        finally:
            session.close()

    def test_newer_date_wins(self, db, client):
        acct, batch = _setup_account(db)
        _seed_txn(db, acct, batch, "2026-06-10", -10000, balance=500000)
        db.commit()
        client.post(
            "/api/accounts/balances",
            json={"balance_date": "2026-06-20", "values": [{"account_id": acct, "balance_ore": 490000}]},
        )
        session = client.app.state.session_factory()
        try:
            assert net_worth_service.bank_balance_at(session, acct, "2026-06-30") == (490000, "manual")
            # före den manuella gäller den härledda
            assert net_worth_service.bank_balance_at(session, acct, "2026-06-15") == (500000, "derived")
        finally:
            session.close()


class TestLoanMath:
    def test_monthly_interest_integer_ore(self):
        # 2 000 000 kr * 3,5 % / 12 = 5 833,33 kr → 583333 ören
        assert net_worth_service.monthly_interest_ore(200000000, 3.5) == 583333
        assert net_worth_service.monthly_interest_ore(0, 3.5) == 0

    def test_projection_amortizes_and_floors_at_zero(self):
        steps = net_worth_service.loan_projection(
            balance_ore=250000, rate_pct=4.0, amortization_ore=100000,
            months=4, start_month="2026-06",
        )
        assert [s["balance_ore"] for s in steps] == [150000, 50000, 0, 0]
        assert steps[0]["month"] == "2026-07"
        assert steps[2]["amortization_ore"] == 50000  # bara det som återstår
        assert steps[3]["interest_ore"] == 0

    def test_month_ends(self):
        assert net_worth_service.month_ends(3, "2026-03") == [
            "2026-01-31", "2026-02-28", "2026-03-31",
        ]


class TestLoansApi:
    def test_crud_roundtrip(self, client):
        res = client.post(
            "/api/loans",
            json={
                "name": "Bolån", "loan_type": "mortgage", "interest_rate_pct": 3.5,
                "monthly_amortization_ore": 300000, "initial_balance_ore": 200000000,
                "balance_date": "2026-06-01",
            },
        )
        assert res.status_code == 201
        loan = res.json()
        assert loan["balance_ore"] == 200000000
        assert loan["monthly_interest_ore"] == 583333

        res = client.patch(f"/api/loans/{loan['id']}", json={"interest_rate_pct": 4.5})
        assert res.status_code == 200
        assert res.json()["monthly_interest_ore"] == 750000

        res = client.post(
            f"/api/loans/{loan['id']}/balances",
            json={"balance_date": "2026-07-01", "balance_ore": 190000000},
        )
        assert res.status_code == 201
        [l] = client.get("/api/loans").json()
        assert l["balance_ore"] == 190000000

        assert client.delete(f"/api/loans/{loan['id']}").status_code == 204
        assert client.get("/api/loans").json() == []

    def test_rate_validation(self, client):
        res = client.post("/api/loans", json={"name": "X", "interest_rate_pct": 45})
        assert res.status_code == 422
        res = client.post("/api/loans", json={"name": "X", "monthly_amortization_ore": -5})
        assert res.status_code == 422


class TestAssetsApi:
    def test_crud_roundtrip(self, client):
        res = client.post(
            "/api/assets",
            json={
                "name": "Bostadsrätt", "asset_type": "home",
                "initial_value_ore": 350000000, "value_date": "2026-06-01",
            },
        )
        assert res.status_code == 201
        asset = res.json()
        assert asset["value_ore"] == 350000000

        res = client.patch(f"/api/assets/{asset['id']}", json={"name": "Lägenheten"})
        assert res.status_code == 200
        assert res.json()["name"] == "Lägenheten"

        res = client.post(
            f"/api/assets/{asset['id']}/values",
            json={"value_date": "2026-07-01", "value_ore": 360000000},
        )
        assert res.status_code == 201
        [a] = client.get("/api/assets").json()
        assert a["value_ore"] == 360000000
        assert len(client.get(f"/api/assets/{asset['id']}/values").json()) == 2

        assert client.delete(f"/api/assets/{asset['id']}").status_code == 204
        assert client.get("/api/assets").json() == []

    def test_same_date_upserts(self, client):
        asset = client.post("/api/assets", json={"name": "Bil", "asset_type": "vehicle"}).json()
        client.post(
            f"/api/assets/{asset['id']}/values",
            json={"value_date": "2026-06-01", "value_ore": 10000000},
        )
        client.post(
            f"/api/assets/{asset['id']}/values",
            json={"value_date": "2026-06-01", "value_ore": 9000000},
        )
        values = client.get(f"/api/assets/{asset['id']}/values").json()
        assert [v["value_ore"] for v in values] == [9000000]

    def test_validation(self, client):
        assert client.post("/api/assets", json={"name": " "}).status_code == 422
        assert client.post("/api/assets", json={"name": "X", "asset_type": "boat"}).status_code == 422
        res = client.post("/api/assets", json={"name": "X", "initial_value_ore": -1})
        assert res.status_code == 422


class TestNetWorthSeries:
    def test_assets_minus_liabilities(self, db, client):
        acct, batch = _setup_account(db)
        today = date.today().isoformat()
        _seed_txn(db, acct, batch, today, -10000, balance=100000)  # 1 000 kr bank
        db.commit()

        # sparande: 5 000 kr
        sav = client.post(
            "/api/savings/accounts", json={"name": "ISK", "asset_class": "equity"}
        ).json()["id"]
        client.post(
            "/api/savings/snapshots",
            json={"snapshot_date": today, "values": [{"savings_account_id": sav, "value_ore": 500000}]},
        )
        # lån: 4 000 kr
        client.post(
            "/api/loans",
            json={"name": "Lån", "interest_rate_pct": 3.0, "monthly_amortization_ore": 10000,
                  "initial_balance_ore": 400000, "balance_date": today},
        )

        # bostad: 30 000 kr
        client.post(
            "/api/assets",
            json={"name": "Bostad", "asset_type": "home",
                  "initial_value_ore": 3000000, "value_date": today},
        )

        nw = client.get("/api/insights/net-worth", params={"months": 3}).json()
        cur = nw["current"]
        assert cur["bank_ore"] == 100000
        assert cur["savings_ore"] == 500000
        assert cur["loans_ore"] == 400000
        assert cur["assets_ore"] == 3000000
        assert cur["net_ore"] == 3200000
        assert cur["liquid_net_ore"] == 200000
        assert cur["monthly_interest_ore"] == net_worth_service.monthly_interest_ore(400000, 3.0)
        assert nw["net_ore"][-1] == 3200000
        assert nw["liquid_net_ore"][-1] == 200000
        assert nw["assets_ore"][-1] == 3000000
        assert nw["sensitivity"]["rate_delta_pct"] == 1.0
        assert nw["sensitivity"]["monthly_interest_ore"] == net_worth_service.monthly_interest_ore(400000, 4.0)
        assert len(nw["projection"]) == 12
        assert nw["projection"][0]["loans_ore"] == 390000

    def test_none_before_first_data(self, db, client):
        acct, batch = _setup_account(db)
        today = date.today().isoformat()
        _seed_txn(db, acct, batch, today, -10000, balance=100000)
        db.commit()
        nw = client.get("/api/insights/net-worth", params={"months": 6}).json()
        assert nw["net_ore"][0] is None
        assert nw["net_ore"][-1] == 100000

    def test_holdings_not_double_counted(self, db, client):
        parent = client.post(
            "/api/savings/accounts", json={"name": "ISK", "asset_class": "equity"}
        ).json()["id"]
        kid = client.post(
            "/api/savings/accounts",
            json={"name": "Fond A", "asset_class": "equity", "parent_id": parent},
        ).json()["id"]
        today = date.today().isoformat()
        client.post(
            "/api/savings/snapshots",
            json={"snapshot_date": today, "values": [{"savings_account_id": kid, "value_ore": 700000}]},
        )
        nw = client.get("/api/insights/net-worth", params={"months": 2}).json()
        assert nw["current"]["savings_ore"] == 700000

    def test_asset_forward_fills_and_inactive_excluded(self, db, client):
        today = date.today().isoformat()
        # värdering för länge sedan framåtfylls till nuläget
        client.post(
            "/api/assets",
            json={"name": "Bostad", "asset_type": "home",
                  "initial_value_ore": 3000000, "value_date": "2020-01-15"},
        )
        inactive = client.post(
            "/api/assets",
            json={"name": "Såld bil", "asset_type": "vehicle",
                  "initial_value_ore": 500000, "value_date": today},
        ).json()
        client.patch(f"/api/assets/{inactive['id']}", json={"is_active": False})

        nw = client.get("/api/insights/net-worth", params={"months": 3}).json()
        assert nw["assets_ore"] == [3000000, 3000000, 3000000]
        assert nw["current"]["assets_ore"] == 3000000
        assert [a["name"] for a in nw["assets"]] == ["Bostad"]
        # inga likvida data alls → likvidt netto är None men totalen finns
        assert nw["liquid_net_ore"][-1] is None
        assert nw["net_ore"][-1] == 3000000

    def test_credit_card_accounts_excluded(self, db, client):
        acct, batch = _setup_account(db, name="Kreditkort", kind="credit_card")
        today = date.today().isoformat()
        _seed_txn(db, acct, batch, today, -10000, balance=50000)
        db.commit()
        nw = client.get("/api/insights/net-worth", params={"months": 2}).json()
        assert nw["current"]["bank_ore"] == 0
        assert nw["bank_accounts"] == []


class TestImportedFixtureBalance:
    def test_swedbank_csv_gives_balance(self, client):
        from pathlib import Path

        acct = client.post("/api/accounts", json={"name": "Lönekonto"}).json()["id"]
        data = (Path(__file__).parent / "fixtures" / "swedbank.csv").read_bytes()
        insp = client.post(
            "/api/import/inspect", files={"file": ("swedbank.csv", data)}
        ).json()["inspection"]
        pid = client.post(
            "/api/import/profiles",
            json={
                "fingerprint": insp["fingerprint"], "name": "Swedbank",
                "file_type": insp["file_type"],
                "column_mapping": insp["suggested_mapping"], "default_account_id": acct,
                "delimiter": insp["delimiter"], "encoding": insp["encoding"],
                "decimal_separator": insp["suggested_decimal_separator"],
                "date_format": insp["suggested_date_format"],
                "header_row_index": insp["header_row_index"],
            },
        ).json()["id"]
        client.post(
            "/api/import/commit",
            files={"file": ("swedbank.csv", data)},
            data={"profile_id": str(pid)},
        )
        session = client.app.state.session_factory()
        try:
            found = net_worth_service.derived_bank_balance(session, acct, "2099-12-31")
            assert found is not None
            assert isinstance(found[1], int)
            nw = client.get("/api/insights/net-worth", params={"months": 2}).json()
            [series] = nw["bank_accounts"]
            assert series["source"] == "derived"
        finally:
            session.close()
