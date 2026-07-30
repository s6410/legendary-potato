"""Inbyggda svenska standardregler för autokategorisering.

Katalogen mappar välkända handlare/nyckelord till den seedade kategoristrukturen.
Kategorier slås upp per namn vid aktivering — saknas en kategori (borttagen eller
omdöpt av användaren) hoppas den posten över i stället för att fela.

Korta tokens ("ica", "sl", "uber") använder prefix/exact i stället för contains,
eftersom contains annars träffar mitt i ord ("musical", "tesla"). Mönstren matchas
mot description_norm som redan är gemener utan kortköps-/datumprefix.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import CategorizationRule, Category
from . import rules as rules_service

# (match_type, pattern, huvudkategori, underkategori)
CATALOG: list[tuple[str, str, str, str]] = [
    # Hälsa
    ("contains", "apotek", "Hälsa", "Apotek"),
    ("contains", "kronans", "Hälsa", "Apotek"),
    ("contains", "folktandvården", "Hälsa", "Vård"),
    ("contains", "folktandvarden", "Hälsa", "Vård"),
    ("prefix", "sats ", "Hälsa", "Träning"),
    ("exact", "sats", "Hälsa", "Träning"),
    ("contains", "friskis", "Hälsa", "Träning"),
    ("contains", "nordic wellness", "Hälsa", "Träning"),
    ("contains", "fitness24", "Hälsa", "Träning"),
    # Mat — Systembolaget saknar egen kategori i trädet och räknas som livsmedel
    ("prefix", "ica", "Mat", "Livsmedel"),
    ("prefix", "coop", "Mat", "Livsmedel"),
    ("prefix", "willys", "Mat", "Livsmedel"),
    ("prefix", "lidl", "Mat", "Livsmedel"),
    ("prefix", "hemköp", "Mat", "Livsmedel"),
    ("prefix", "hemkop", "Mat", "Livsmedel"),
    ("prefix", "city gross", "Mat", "Livsmedel"),
    ("contains", "systembolaget", "Mat", "Livsmedel"),
    ("contains", "pressbyrån", "Mat", "Café"),
    ("contains", "pressbyran", "Mat", "Café"),
    ("contains", "espresso house", "Mat", "Café"),
    ("contains", "waynes coffee", "Mat", "Café"),
    ("contains", "mcdonald", "Mat", "Restaurang"),
    ("contains", "burger king", "Mat", "Restaurang"),
    ("contains", "max burgers", "Mat", "Restaurang"),
    ("contains", "foodora", "Mat", "Restaurang"),
    # prefix (inte contains) — annars vinner prefixregeln "uber" på typordningen
    ("prefix", "uber eats", "Mat", "Restaurang"),
    # Transport
    ("exact", "sl", "Transport", "Kollektivtrafik"),
    ("prefix", "sl ", "Transport", "Kollektivtrafik"),
    ("contains", "skånetrafiken", "Transport", "Kollektivtrafik"),
    ("contains", "skanetrafiken", "Transport", "Kollektivtrafik"),
    ("contains", "västtrafik", "Transport", "Kollektivtrafik"),
    ("contains", "vasttrafik", "Transport", "Kollektivtrafik"),
    ("prefix", "sj ", "Transport", "Kollektivtrafik"),
    ("contains", "circle k", "Transport", "Drivmedel"),
    ("contains", "okq8", "Transport", "Drivmedel"),
    ("contains", "preem", "Transport", "Drivmedel"),
    ("prefix", "ingo", "Transport", "Drivmedel"),
    ("prefix", "st1", "Transport", "Drivmedel"),
    ("prefix", "shell", "Transport", "Drivmedel"),
    ("contains", "easypark", "Transport", "Parkering"),
    ("contains", "aimo park", "Transport", "Parkering"),
    ("contains", "apcoa", "Transport", "Parkering"),
    ("contains", "parkster", "Transport", "Parkering"),
    ("contains", "taxi", "Transport", "Taxi"),
    ("prefix", "uber", "Transport", "Taxi"),
    ("contains", "bolt.eu", "Transport", "Taxi"),
    # Abonnemang
    ("contains", "spotify", "Abonnemang", "Streaming"),
    ("contains", "netflix", "Abonnemang", "Streaming"),
    ("contains", "hbo", "Abonnemang", "Streaming"),
    ("contains", "viaplay", "Abonnemang", "Streaming"),
    ("contains", "disney plus", "Abonnemang", "Streaming"),
    ("contains", "disney+", "Abonnemang", "Streaming"),
    ("contains", "telia", "Abonnemang", "Mobil"),
    ("contains", "tele2", "Abonnemang", "Mobil"),
    ("contains", "telenor", "Abonnemang", "Mobil"),
    ("contains", "comviq", "Abonnemang", "Mobil"),
    ("contains", "hallon", "Abonnemang", "Mobil"),
    ("contains", "halebop", "Abonnemang", "Mobil"),
    # Nöje & Fritid
    ("contains", "filmstaden", "Nöje & Fritid", "Kultur"),
    ("contains", "sf bio", "Nöje & Fritid", "Kultur"),
    ("contains", "sf anytime", "Nöje & Fritid", "Kultur"),
    # Shopping
    ("contains", "h&m", "Shopping", "Kläder"),
    ("contains", "zalando", "Shopping", "Kläder"),
    ("contains", "lindex", "Shopping", "Kläder"),
    ("contains", "kappahl", "Shopping", "Kläder"),
    ("prefix", "ikea", "Shopping", "Hem & Inredning"),
    ("prefix", "jysk", "Shopping", "Hem & Inredning"),
    ("prefix", "rusta", "Shopping", "Hem & Inredning"),
    ("contains", "clas ohlson", "Shopping", "Hem & Inredning"),
    ("contains", "bauhaus", "Shopping", "Hem & Inredning"),
    ("contains", "hornbach", "Shopping", "Hem & Inredning"),
    ("contains", "elgiganten", "Shopping", "Elektronik"),
    ("contains", "webhallen", "Shopping", "Elektronik"),
    ("contains", "kjell &", "Shopping", "Elektronik"),
]


def _category_lookup(db: Session) -> dict[tuple[str, str], int]:
    """(huvudkategori, underkategori) → category_id för den seedade strukturen."""
    cats = list(db.scalars(select(Category)))
    by_id = {c.id: c for c in cats}
    lookup: dict[tuple[str, str], int] = {}
    for c in cats:
        if c.parent_id is not None and c.parent_id in by_id:
            lookup[(by_id[c.parent_id].name, c.name)] = c.id
    return lookup


def _existing_builtin_patterns(db: Session) -> set[tuple[str, str]]:
    return {
        (r.match_type, r.pattern)
        for r in db.scalars(
            select(CategorizationRule).where(CategorizationRule.origin == "builtin")
        )
    }


def _colliding_patterns(db: Session) -> set[tuple[str, str]]:
    """Globala mönster som redan finns (oavsett origin) — UNIQUE-skydd."""
    return {
        (r.match_type, r.pattern)
        for r in db.scalars(
            select(CategorizationRule).where(CategorizationRule.account_id.is_(None))
        )
    }


def is_active(db: Session) -> bool:
    return (
        db.scalar(
            select(CategorizationRule.id)
            .where(CategorizationRule.origin == "builtin")
            .limit(1)
        )
        is not None
    )


def preview_builtin(db: Session) -> dict:
    """Katalogen med träffantal bland okategoriserade (ej manuella) transaktioner."""
    from ..db.models import Transaction

    lookup = _category_lookup(db)
    existing = _colliding_patterns(db)
    uncategorized = [
        (t.description_norm, t.account_id)
        for t in db.scalars(select(Transaction).where(Transaction.category_id.is_(None)))
    ]
    rows = []
    total = 0
    for match_type, pattern, parent, child in CATALOG:
        cat_id = lookup.get((parent, child))
        probe = CategorizationRule(
            match_type=match_type, pattern=pattern, category_id=cat_id or 0
        )
        count = (
            sum(
                1
                for norm, acct in uncategorized
                if rules_service.match_rule([probe], norm, acct)
            )
            if cat_id is not None
            else 0
        )
        rows.append(
            {
                "match_type": match_type,
                "pattern": pattern,
                "category_path": f"{parent} › {child}",
                "category_missing": cat_id is None,
                "exists": (match_type, pattern) in existing,
                "match_count": count,
            }
        )
        if cat_id is not None and (match_type, pattern) not in existing:
            total += count
    return {"rules": rows, "total_match_count": total, "active": is_active(db)}


def activate_builtin(db: Session) -> dict:
    """Skapa saknade standardregler och kör dem mot okategoriserade transaktioner."""
    lookup = _category_lookup(db)
    existing = _colliding_patterns(db)
    created = 0
    for match_type, pattern, parent, child in CATALOG:
        cat_id = lookup.get((parent, child))
        if cat_id is None or (match_type, pattern) in existing:
            continue
        db.add(
            CategorizationRule(
                match_type=match_type,
                pattern=pattern,
                category_id=cat_id,
                origin="builtin",
            )
        )
        existing.add((match_type, pattern))
        created += 1
    db.flush()
    affected = rules_service.apply_rules_to_uncategorized(db) if created else 0
    return {"created": created, "affected": affected}


def deactivate_builtin(db: Session) -> dict:
    """Ta bort alla standardregler och frigör transaktionerna de kategoriserat."""
    from ..db.models import Transaction

    removed = 0
    cleared = 0
    for rule in list(
        db.scalars(select(CategorizationRule).where(CategorizationRule.origin == "builtin"))
    ):
        cleared += (
            db.query(Transaction)
            .filter(
                Transaction.applied_rule_id == rule.id,
                Transaction.category_source == "rule",
            )
            .update(
                {"category_id": None, "category_source": None, "applied_rule_id": None},
                synchronize_session=False,
            )
        )
        db.delete(rule)
        removed += 1
    return {"removed": removed, "cleared": cleared}
