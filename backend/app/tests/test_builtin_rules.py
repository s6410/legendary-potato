"""Inbyggda standardregler: precedens, aktivering, idempotens och återtagning."""
from sqlalchemy import select

from app.db.models import Account, CategorizationRule, Category, ImportBatch, ImportFormatProfile, Transaction
from app.services import builtin_rules as builtin_service
from app.services import rules as rules_service
from app.services.normalize import normalize_description


def _setup(db):
    a = Account(name="Konto")
    db.add(a)
    db.flush()
    p = ImportFormatProfile(fingerprint="fp", name="P", file_type="csv", column_mapping="{}")
    db.add(p)
    db.flush()
    b = ImportBatch(account_id=a.id, profile_id=p.id)
    db.add(b)
    db.flush()
    return a.id, b.id


def _seed_txn(db, account_id, batch_id, desc, category_id=None, category_source=None, i=[0]):
    i[0] += 1
    txn = Transaction(
        account_id=account_id,
        batch_id=batch_id,
        booked_date="2026-06-01",
        amount_ore=-10000,
        description_raw=desc,
        description_norm=normalize_description(desc),
        category_id=category_id,
        category_source=category_source,
        dedup_hash=f"builtin-{i[0]}",
        occurrence_index=0,
    )
    db.add(txn)
    db.flush()
    return txn


def _cat_id(db, parent_name, child_name):
    cats = list(db.scalars(select(Category)))
    by_id = {c.id: c for c in cats}
    for c in cats:
        if c.parent_id and by_id[c.parent_id].name == parent_name and c.name == child_name:
            return c.id
    raise AssertionError(f"kategori saknas: {parent_name}/{child_name}")


class TestPrecedence:
    def test_user_rule_beats_builtin(self, db):
        _setup(db)
        builtin_service.activate_builtin(db)
        user_rule = CategorizationRule(
            match_type="contains",
            pattern="ica",
            category_id=_cat_id(db, "Mat", "Lunch"),
            origin="user",
        )
        db.add(user_rule)
        db.flush()

        rules = rules_service.load_rules(db)
        winner = rules_service.match_rule(rules, "ica supermarket söder")
        assert winner is not None
        assert winner.origin == "user"

    def test_builtin_matches_when_no_user_rule(self, db):
        _setup(db)
        builtin_service.activate_builtin(db)
        rules = rules_service.load_rules(db)
        winner = rules_service.match_rule(rules, "apoteket hjärtat stockholm")
        assert winner is not None
        assert winner.origin == "builtin"
        assert winner.category_id == _cat_id(db, "Hälsa", "Apotek")

    def test_short_tokens_do_not_match_inside_words(self, db):
        _setup(db)
        builtin_service.activate_builtin(db)
        rules = rules_service.load_rules(db)
        # "sl" är exact/prefix — får inte träffa "tesla", "ica" inte "musical"
        assert rules_service.match_rule(rules, "tesla store") is None
        assert rules_service.match_rule(rules, "musical instruments ab") is None
        assert rules_service.match_rule(rules, "sl") is not None
        assert rules_service.match_rule(rules, "sl access resa") is not None

    def test_uber_eats_beats_uber(self, db):
        _setup(db)
        builtin_service.activate_builtin(db)
        rules = rules_service.load_rules(db)
        eats = rules_service.match_rule(rules, "uber eats stockholm")
        assert eats.category_id == _cat_id(db, "Mat", "Restaurang")
        ride = rules_service.match_rule(rules, "uber trip stockholm")
        assert ride.category_id == _cat_id(db, "Transport", "Taxi")


class TestActivation:
    def test_activation_categorizes_uncategorized(self, db):
        acct, batch = _setup(db)
        _seed_txn(db, acct, batch, "KORTKÖP 250601 APOTEK HJARTAT")
        _seed_txn(db, acct, batch, "ICA SUPERMARKET SÖDER")
        result = builtin_service.activate_builtin(db)
        assert result["created"] > 0
        assert result["affected"] == 2

    def test_activation_is_idempotent(self, db):
        _setup(db)
        first = builtin_service.activate_builtin(db)
        second = builtin_service.activate_builtin(db)
        assert first["created"] > 0
        assert second["created"] == 0

    def test_manual_categorization_untouched(self, db):
        acct, batch = _setup(db)
        lunch = _cat_id(db, "Mat", "Lunch")
        txn = _seed_txn(db, acct, batch, "ICA SUPERMARKET", category_id=lunch, category_source="manual")
        builtin_service.activate_builtin(db)
        db.flush()
        assert txn.category_id == lunch
        assert txn.category_source == "manual"

    def test_existing_user_pattern_not_duplicated(self, db):
        _setup(db)
        db.add(
            CategorizationRule(
                match_type="contains",
                pattern="apotek",
                category_id=_cat_id(db, "Mat", "Lunch"),
                origin="user",
            )
        )
        db.flush()
        builtin_service.activate_builtin(db)
        apotek_rules = list(
            db.scalars(
                select(CategorizationRule).where(
                    CategorizationRule.match_type == "contains",
                    CategorizationRule.pattern == "apotek",
                )
            )
        )
        assert len(apotek_rules) == 1
        assert apotek_rules[0].origin == "user"

    def test_preview_counts_match_activation(self, db):
        acct, batch = _setup(db)
        _seed_txn(db, acct, batch, "APOTEK HJARTAT")
        _seed_txn(db, acct, batch, "SPOTIFY AB")
        _seed_txn(db, acct, batch, "HELT OKÄND HANDLARE")
        preview = builtin_service.preview_builtin(db)
        assert preview["active"] is False
        assert preview["total_match_count"] == 2
        result = builtin_service.activate_builtin(db)
        assert result["affected"] == preview["total_match_count"]
        assert builtin_service.preview_builtin(db)["active"] is True


class TestDeactivation:
    def test_deactivate_clears_builtin_categorizations(self, db):
        acct, batch = _setup(db)
        txn = _seed_txn(db, acct, batch, "APOTEK HJARTAT")
        builtin_service.activate_builtin(db)
        db.flush()
        assert txn.category_source == "rule"
        result = builtin_service.deactivate_builtin(db)
        assert result["removed"] > 0
        assert result["cleared"] == 1
        db.expire_all()
        assert txn.category_id is None
        assert txn.category_source is None


class TestReclaim:
    def test_new_user_rule_reclaims_from_builtin(self, db, client):
        acct, batch = _setup(db)
        txn = _seed_txn(db, acct, batch, "ICA SUPERMARKET SÖDER")
        builtin_service.activate_builtin(db)
        db.flush()
        livsmedel = _cat_id(db, "Mat", "Livsmedel")
        assert txn.category_id == livsmedel
        db.commit()

        lunch = _cat_id(db, "Mat", "Lunch")
        res = client.post(
            "/api/rules",
            json={"match_type": "contains", "pattern": "ica supermarket", "category_id": lunch},
        )
        assert res.status_code == 201
        assert res.json()["affected"] == 1
        db.expire_all()
        assert txn.category_id == lunch
        assert txn.category_source == "rule"

    def test_edited_builtin_becomes_user_rule(self, db, client):
        _setup(db)
        builtin_service.activate_builtin(db)
        db.commit()
        rule = db.scalar(
            select(CategorizationRule).where(
                CategorizationRule.origin == "builtin",
                CategorizationRule.pattern == "apotek",
            )
        )
        res = client.patch(f"/api/rules/{rule.id}", json={"priority": 5})
        assert res.status_code == 200
        db.expire_all()
        assert rule.origin == "user"


class TestApi:
    def test_endpoints_roundtrip(self, client):
        preview = client.get("/api/rules/builtin/preview").json()
        assert preview["active"] is False
        assert len(preview["rules"]) > 30

        activated = client.post("/api/rules/builtin/activate").json()
        assert activated["created"] == len(
            [r for r in preview["rules"] if not r["exists"] and not r["category_missing"]]
        )
        rules = client.get("/api/rules").json()
        assert all(r["origin"] == "builtin" for r in rules)

        deactivated = client.post("/api/rules/builtin/deactivate").json()
        assert deactivated["removed"] == activated["created"]
        assert client.get("/api/rules").json() == []
