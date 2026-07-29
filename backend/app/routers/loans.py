"""Lån (bolån m.m.): CRUD och skuldsaldon för nettoförmögenhetsvyn."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Loan, LoanBalance
from ..deps import get_db
from ..services import net_worth as net_worth_service

router = APIRouter(prefix="/loans", tags=["loans"])

LOAN_TYPES = ("mortgage", "student", "car", "other")


def _validate_terms(rate_pct: float, amortization_ore: int) -> None:
    if not 0 <= rate_pct <= 30:
        raise HTTPException(422, "Räntan måste vara mellan 0 och 30 procent")
    if amortization_ore < 0:
        raise HTTPException(422, "Amorteringen kan inte vara negativ")


def _validate_date(value: str) -> str:
    try:
        date.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, "Ogiltigt datum (använd ÅÅÅÅ-MM-DD)")
    return value


def _dict(db: Session, loan: Loan) -> dict:
    today = date.today().isoformat()
    balance = net_worth_service.loan_balance_at(db, loan.id, today)
    return {
        "id": loan.id,
        "name": loan.name,
        "loan_type": loan.loan_type,
        "interest_rate_pct": loan.interest_rate_pct,
        "monthly_amortization_ore": loan.monthly_amortization_ore,
        "rate_fixed_until": loan.rate_fixed_until,
        "note": loan.note,
        "is_active": bool(loan.is_active),
        "balance_ore": balance,
        "monthly_interest_ore": (
            net_worth_service.monthly_interest_ore(balance, loan.interest_rate_pct)
            if balance is not None
            else None
        ),
    }


@router.get("")
def list_loans(db: Session = Depends(get_db)) -> list[dict]:
    return [_dict(db, l) for l in db.scalars(select(Loan).order_by(Loan.id))]


class LoanIn(BaseModel):
    name: str
    loan_type: str = "mortgage"
    interest_rate_pct: float = 0.0
    monthly_amortization_ore: int = 0
    rate_fixed_until: str | None = None
    note: str | None = None
    initial_balance_ore: int | None = None
    balance_date: str | None = None


@router.post("", status_code=201)
def create_loan(body: LoanIn, db: Session = Depends(get_db)) -> dict:
    if not body.name.strip():
        raise HTTPException(422, "Ange ett namn")
    if body.loan_type not in LOAN_TYPES:
        raise HTTPException(422, "Ogiltig lånetyp")
    _validate_terms(body.interest_rate_pct, body.monthly_amortization_ore)
    if body.rate_fixed_until:
        _validate_date(body.rate_fixed_until)
    loan = Loan(
        name=body.name.strip(),
        loan_type=body.loan_type,
        interest_rate_pct=body.interest_rate_pct,
        monthly_amortization_ore=body.monthly_amortization_ore,
        rate_fixed_until=body.rate_fixed_until,
        note=body.note,
    )
    db.add(loan)
    db.flush()
    if body.initial_balance_ore is not None:
        if body.initial_balance_ore < 0:
            raise HTTPException(422, "Skulden kan inte vara negativ")
        db.add(
            LoanBalance(
                loan_id=loan.id,
                balance_date=_validate_date(body.balance_date or date.today().isoformat()),
                balance_ore=body.initial_balance_ore,
            )
        )
        db.flush()
    return _dict(db, loan)


class LoanPatch(BaseModel):
    name: str | None = None
    loan_type: str | None = None
    interest_rate_pct: float | None = None
    monthly_amortization_ore: int | None = None
    rate_fixed_until: str | None = None
    clear_rate_fixed_until: bool = False
    note: str | None = None
    is_active: bool | None = None


@router.patch("/{loan_id}")
def update_loan(loan_id: int, body: LoanPatch, db: Session = Depends(get_db)) -> dict:
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(404, "Lånet finns inte")
    if body.name is not None:
        if not body.name.strip():
            raise HTTPException(422, "Ange ett namn")
        loan.name = body.name.strip()
    if body.loan_type is not None:
        if body.loan_type not in LOAN_TYPES:
            raise HTTPException(422, "Ogiltig lånetyp")
        loan.loan_type = body.loan_type
    _validate_terms(
        body.interest_rate_pct if body.interest_rate_pct is not None else loan.interest_rate_pct,
        body.monthly_amortization_ore
        if body.monthly_amortization_ore is not None
        else loan.monthly_amortization_ore,
    )
    if body.interest_rate_pct is not None:
        loan.interest_rate_pct = body.interest_rate_pct
    if body.monthly_amortization_ore is not None:
        loan.monthly_amortization_ore = body.monthly_amortization_ore
    if body.clear_rate_fixed_until:
        loan.rate_fixed_until = None
    elif body.rate_fixed_until is not None:
        loan.rate_fixed_until = _validate_date(body.rate_fixed_until)
    if body.note is not None:
        loan.note = body.note or None
    if body.is_active is not None:
        loan.is_active = int(body.is_active)
    db.flush()
    return _dict(db, loan)


@router.delete("/{loan_id}", status_code=204)
def delete_loan(loan_id: int, db: Session = Depends(get_db)) -> None:
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(404, "Lånet finns inte")
    db.query(LoanBalance).filter(LoanBalance.loan_id == loan_id).delete(synchronize_session=False)
    db.delete(loan)


@router.get("/{loan_id}/balances")
def list_balances(loan_id: int, db: Session = Depends(get_db)) -> list[dict]:
    if not db.get(Loan, loan_id):
        raise HTTPException(404, "Lånet finns inte")
    return [
        {"id": b.id, "balance_date": b.balance_date, "balance_ore": b.balance_ore}
        for b in db.scalars(
            select(LoanBalance)
            .where(LoanBalance.loan_id == loan_id)
            .order_by(LoanBalance.balance_date.desc())
        )
    ]


class BalanceIn(BaseModel):
    balance_date: str
    balance_ore: int


@router.post("/{loan_id}/balances", status_code=201)
def add_balance(loan_id: int, body: BalanceIn, db: Session = Depends(get_db)) -> dict:
    if not db.get(Loan, loan_id):
        raise HTTPException(404, "Lånet finns inte")
    _validate_date(body.balance_date)
    if body.balance_ore < 0:
        raise HTTPException(422, "Skulden kan inte vara negativ")
    existing = db.scalar(
        select(LoanBalance).where(
            LoanBalance.loan_id == loan_id, LoanBalance.balance_date == body.balance_date
        )
    )
    if existing:
        existing.balance_ore = body.balance_ore
        db.flush()
        return {"id": existing.id}
    balance = LoanBalance(
        loan_id=loan_id, balance_date=body.balance_date, balance_ore=body.balance_ore
    )
    db.add(balance)
    db.flush()
    return {"id": balance.id}


@router.delete("/balances/{balance_id}", status_code=204)
def delete_balance(balance_id: int, db: Session = Depends(get_db)) -> None:
    b = db.get(LoanBalance, balance_id)
    if not b:
        raise HTTPException(404, "Saldot finns inte")
    db.delete(b)
