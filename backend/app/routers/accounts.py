"""Konton (transaktionskonton — sparkonton ligger under /savings)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import Account, AccountBalanceSnapshot, Transaction
from ..deps import get_db

router = APIRouter(prefix="/accounts", tags=["accounts"])


class AccountIn(BaseModel):
    name: str
    kind: str = "checking"
    currency: str = "SEK"


def _dict(a: Account, txn_count: int = 0) -> dict:
    return {
        "id": a.id,
        "name": a.name,
        "kind": a.kind,
        "currency": a.currency,
        "is_active": bool(a.is_active),
        "transaction_count": txn_count,
    }


@router.get("")
def list_accounts(db: Session = Depends(get_db)) -> list[dict]:
    counts = dict(
        db.execute(
            select(Transaction.account_id, func.count()).group_by(Transaction.account_id)
        ).all()
    )
    return [_dict(a, counts.get(a.id, 0)) for a in db.scalars(select(Account).order_by(Account.id))]


@router.post("", status_code=201)
def create_account(body: AccountIn, db: Session = Depends(get_db)) -> dict:
    account = Account(name=body.name, kind=body.kind, currency=body.currency)
    db.add(account)
    db.flush()
    return _dict(account)


@router.patch("/{account_id}")
def update_account(account_id: int, body: dict, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Kontot finns inte")
    for k in ("name", "kind", "currency", "is_active"):
        if k in body:
            setattr(account, k, int(body[k]) if k == "is_active" else body[k])
    db.flush()
    return _dict(account)


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: int, db: Session = Depends(get_db)) -> None:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Kontot finns inte")
    has_txns = db.scalar(select(Transaction.id).where(Transaction.account_id == account_id).limit(1))
    if has_txns:
        raise HTTPException(409, "Kontot har transaktioner — inaktivera det i stället")
    db.delete(account)


# --- manuella kontosaldon (för nettoförmögenhetsvyn) ------------------------


class BalanceValue(BaseModel):
    account_id: int
    balance_ore: int


class BalancesIn(BaseModel):
    balance_date: str
    values: list[BalanceValue]


@router.get("/{account_id}/balances")
def list_balances(account_id: int, db: Session = Depends(get_db)) -> list[dict]:
    if not db.get(Account, account_id):
        raise HTTPException(404, "Kontot finns inte")
    return [
        {"id": b.id, "balance_date": b.balance_date, "balance_ore": b.balance_ore}
        for b in db.scalars(
            select(AccountBalanceSnapshot)
            .where(AccountBalanceSnapshot.account_id == account_id)
            .order_by(AccountBalanceSnapshot.balance_date.desc())
        )
    ]


@router.post("/balances", status_code=201)
def add_balances(body: BalancesIn, db: Session = Depends(get_db)) -> dict:
    try:
        date.fromisoformat(body.balance_date)
    except ValueError:
        raise HTTPException(422, "Ogiltigt datum (använd ÅÅÅÅ-MM-DD)")
    saved = 0
    for v in body.values:
        if not db.get(Account, v.account_id):
            raise HTTPException(422, f"Konto {v.account_id} finns inte")
        existing = db.scalar(
            select(AccountBalanceSnapshot).where(
                AccountBalanceSnapshot.account_id == v.account_id,
                AccountBalanceSnapshot.balance_date == body.balance_date,
            )
        )
        if existing:
            existing.balance_ore = v.balance_ore
        else:
            db.add(
                AccountBalanceSnapshot(
                    account_id=v.account_id,
                    balance_date=body.balance_date,
                    balance_ore=v.balance_ore,
                )
            )
        saved += 1
    db.flush()
    return {"saved": saved}


@router.delete("/balances/{snapshot_id}", status_code=204)
def delete_balance(snapshot_id: int, db: Session = Depends(get_db)) -> None:
    b = db.get(AccountBalanceSnapshot, snapshot_id)
    if not b:
        raise HTTPException(404, "Saldot finns inte")
    db.delete(b)
