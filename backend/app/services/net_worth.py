"""Nettoförmögenhet: bankkonton + sparande + övriga tillgångar − lån.

Totalt netto (net_ore) inkluderar övriga tillgångar (bostad m.m.); likvidt
netto (liquid_net_ore) är bank + sparande − lån. Övriga tillgångar värderas
med manuella snapshots som framåtfylls, samma mönster som lånen.

Banksaldon härleds i första hand ur importerade transaktioners saldokolumn
(transactions.balance_ore). För konton utan saldokolumn — eller för rättelser —
finns manuella ögonblicksbilder (account_balance_snapshots); nyaste datum
vinner, manuell vid lika datum. Kreditkortskonton ingår inte i bankserien.

Lån följer sparandemönstret: aktuella villkor på lånet + saldosnapshots som
framåtfylls. Månadsränta beräknas i heltalsören: round(saldo * ränta / 1200).
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import (
    Account,
    AccountBalanceSnapshot,
    Asset,
    AssetValueSnapshot,
    Loan,
    LoanBalance,
    SavingsAccount,
    SavingsSnapshot,
    Transaction,
)


def month_ends(months: int, end_month: str | None = None) -> list[str]:
    """Sista dagen i var och en av de senaste `months` månaderna, stigande."""
    if end_month is None:
        end_month = date.today().strftime("%Y-%m")
    year, month = int(end_month[:4]), int(end_month[5:7])
    out: list[str] = []
    for _ in range(months):
        if month == 12:
            last_day = 31
        else:
            last_day = (date(year, month + 1, 1) - date(year, month, 1)).days
        out.append(f"{year:04d}-{month:02d}-{last_day:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(out))


def monthly_interest_ore(balance_ore: int, rate_pct: float) -> int:
    return round(balance_ore * rate_pct / 1200)


def derived_bank_balance(db: Session, account_id: int, as_of: str) -> tuple[str, int] | None:
    """(datum, saldo) från senaste importerade transaktionen med saldo ≤ as_of.

    Flera transaktioner kan dela senaste dagen utan bevarad radordning. Rad r
    antas vara sist om ingen annan samma-dag-rad s kedjar efter den
    (s.balance_ore - s.amount_ore == r.balance_ore); annars högsta id.
    """
    last_date = db.scalar(
        select(Transaction.booked_date)
        .where(
            Transaction.account_id == account_id,
            Transaction.balance_ore.is_not(None),
            Transaction.booked_date <= as_of,
        )
        .order_by(Transaction.booked_date.desc())
        .limit(1)
    )
    if last_date is None:
        return None
    rows = list(
        db.scalars(
            select(Transaction).where(
                Transaction.account_id == account_id,
                Transaction.balance_ore.is_not(None),
                Transaction.booked_date == last_date,
            )
        )
    )
    if len(rows) == 1:
        return last_date, rows[0].balance_ore  # type: ignore[return-value]
    candidates = [
        r
        for r in rows
        if not any(
            s.id != r.id and s.balance_ore - s.amount_ore == r.balance_ore for s in rows
        )
    ]
    chosen = max(candidates or rows, key=lambda r: r.id)
    return last_date, chosen.balance_ore  # type: ignore[return-value]


def bank_balance_at(db: Session, account_id: int, as_of: str) -> tuple[int, str] | None:
    """(saldo, källa 'derived'|'manual') vid as_of — nyaste datum vinner."""
    derived = derived_bank_balance(db, account_id, as_of)
    manual_row = db.execute(
        select(AccountBalanceSnapshot.balance_date, AccountBalanceSnapshot.balance_ore)
        .where(
            AccountBalanceSnapshot.account_id == account_id,
            AccountBalanceSnapshot.balance_date <= as_of,
        )
        .order_by(AccountBalanceSnapshot.balance_date.desc())
        .limit(1)
    ).first()
    if derived is None and manual_row is None:
        return None
    if manual_row is None:
        return derived[1], "derived"  # type: ignore[index]
    if derived is None or manual_row[0] >= derived[0]:
        return manual_row[1], "manual"
    return derived[1], "derived"


def _bank_accounts(db: Session) -> list[Account]:
    return [
        a
        for a in db.scalars(select(Account).where(Account.is_active == 1).order_by(Account.id))
        if a.kind != "credit_card"
    ]


def savings_value_at(db: Session, as_of: str) -> int | None:
    """Summan av aktiva löv-sparkonton (innehav räknas, inte deras föräldrar)."""
    accounts = list(db.scalars(select(SavingsAccount).where(SavingsAccount.is_active == 1)))
    parent_ids = {a.parent_id for a in accounts if a.parent_id is not None}
    leaf_ids = {a.id for a in accounts if a.id not in parent_ids}
    latest: dict[int, int] = {}
    found = False
    for snap in db.scalars(
        select(SavingsSnapshot)
        .where(SavingsSnapshot.snapshot_date <= as_of)
        .order_by(SavingsSnapshot.snapshot_date)
    ):
        if snap.savings_account_id in leaf_ids:
            latest[snap.savings_account_id] = snap.value_ore
            found = True
    if not found:
        return None
    return sum(latest.values())


def asset_value_at(db: Session, asset_id: int, as_of: str) -> int | None:
    return db.scalar(
        select(AssetValueSnapshot.value_ore)
        .where(AssetValueSnapshot.asset_id == asset_id, AssetValueSnapshot.value_date <= as_of)
        .order_by(AssetValueSnapshot.value_date.desc())
        .limit(1)
    )


def loan_balance_at(db: Session, loan_id: int, as_of: str) -> int | None:
    return db.scalar(
        select(LoanBalance.balance_ore)
        .where(LoanBalance.loan_id == loan_id, LoanBalance.balance_date <= as_of)
        .order_by(LoanBalance.balance_date.desc())
        .limit(1)
    )


def loan_projection(
    balance_ore: int, rate_pct: float, amortization_ore: int, months: int, start_month: str
) -> list[dict]:
    """Framskrivning månad för månad: ränta på ingående saldo, sedan amortering."""
    year, month = int(start_month[:4]), int(start_month[5:7])
    out = []
    balance = balance_ore
    for _ in range(months):
        month += 1
        if month == 13:
            year, month = year + 1, 1
        interest = monthly_interest_ore(balance, rate_pct)
        amortization = min(balance, amortization_ore)
        balance -= amortization
        out.append(
            {
                "month": f"{year:04d}-{month:02d}",
                "balance_ore": balance,
                "interest_ore": interest,
                "amortization_ore": amortization,
            }
        )
    return out


def net_worth_series(db: Session, months: int = 24) -> dict:
    """Tidsserie + nuläge för tillgångar, skulder och netto.

    Värden är None före kontots/lånets första kända datapunkt — samma
    konvention som /savings/history.
    """
    dates = month_ends(months)
    month_labels = [d[:7] for d in dates]
    today = date.today().isoformat()

    bank_accounts = _bank_accounts(db)
    bank_series = []
    for account in bank_accounts:
        values: list[int | None] = []
        sources: set[str] = set()
        for d in dates:
            found = bank_balance_at(db, account.id, d)
            if found is None:
                values.append(None)
            else:
                values.append(found[0])
                sources.add(found[1])
        if all(v is None for v in values):
            continue
        current = bank_balance_at(db, account.id, today)
        bank_series.append(
            {
                "account_id": account.id,
                "name": account.name,
                "values": values,
                "current_ore": current[0] if current else None,
                "source": "mixed" if len(sources) > 1 else (next(iter(sources), "derived")),
            }
        )

    loans = list(db.scalars(select(Loan).where(Loan.is_active == 1).order_by(Loan.id)))
    loan_series = []
    for loan in loans:
        values = [loan_balance_at(db, loan.id, d) for d in dates]
        current_balance = loan_balance_at(db, loan.id, today)
        loan_series.append(
            {
                "loan_id": loan.id,
                "name": loan.name,
                "values": values,
                "current_ore": current_balance,
            }
        )

    assets = list(db.scalars(select(Asset).where(Asset.is_active == 1).order_by(Asset.id)))
    asset_series = []
    for asset in assets:
        values = [asset_value_at(db, asset.id, d) for d in dates]
        asset_series.append(
            {
                "asset_id": asset.id,
                "name": asset.name,
                "asset_type": asset.asset_type,
                "values": values,
                "current_ore": asset_value_at(db, asset.id, today),
            }
        )

    savings_values = [savings_value_at(db, d) for d in dates]

    def col_sum(series: list[dict], i: int) -> int | None:
        vals = [s["values"][i] for s in series]
        if all(v is None for v in vals):
            return None
        return sum(v for v in vals if v is not None)

    bank_totals = [col_sum(bank_series, i) for i in range(len(dates))]
    loan_totals = [col_sum(loan_series, i) for i in range(len(dates))]
    asset_totals = [col_sum(asset_series, i) for i in range(len(dates))]
    net = []
    liquid_net = []
    for i in range(len(dates)):
        liquid_parts = [bank_totals[i], savings_values[i], loan_totals[i]]
        if all(p is None for p in liquid_parts):
            liquid_net.append(None)
        else:
            liquid_net.append(
                (bank_totals[i] or 0) + (savings_values[i] or 0) - (loan_totals[i] or 0)
            )
        if liquid_net[i] is None and asset_totals[i] is None:
            net.append(None)
        else:
            net.append((liquid_net[i] or 0) + (asset_totals[i] or 0))

    # nuläge
    current_bank = sum(s["current_ore"] or 0 for s in bank_series)
    current_savings = savings_value_at(db, today) or 0
    current_loans = sum(l["current_ore"] or 0 for l in loan_series)
    current_assets = sum(a["current_ore"] or 0 for a in asset_series)
    interest_now = sum(
        monthly_interest_ore(l["current_ore"] or 0, loan.interest_rate_pct)
        for l, loan in zip(loan_series, loans)
    )
    amortization_now = sum(
        loan.monthly_amortization_ore for l, loan in zip(loan_series, loans) if l["current_ore"]
    )
    rate_delta = 1.0
    interest_plus_delta = sum(
        monthly_interest_ore(l["current_ore"] or 0, loan.interest_rate_pct + rate_delta)
        for l, loan in zip(loan_series, loans)
    )

    # skuldprojektion 12 månader framåt (summerad över lånen)
    horizon = 12
    projection = [
        {"month": None, "loans_ore": 0, "interest_ore": 0} for _ in range(horizon)
    ]
    for l, loan in zip(loan_series, loans):
        if not l["current_ore"]:
            continue
        for i, step in enumerate(
            loan_projection(
                l["current_ore"], loan.interest_rate_pct,
                loan.monthly_amortization_ore, horizon, today[:7],
            )
        ):
            projection[i]["month"] = step["month"]
            projection[i]["loans_ore"] += step["balance_ore"]
            projection[i]["interest_ore"] += step["interest_ore"]
    projection = [p for p in projection if p["month"] is not None]

    return {
        "months": month_labels,
        "bank_ore": bank_totals,
        "savings_ore": savings_values,
        "loans_ore": loan_totals,
        "assets_ore": asset_totals,
        "net_ore": net,
        "liquid_net_ore": liquid_net,
        "bank_accounts": bank_series,
        "loans": loan_series,
        "assets": asset_series,
        "current": {
            "bank_ore": current_bank,
            "savings_ore": current_savings,
            "loans_ore": current_loans,
            "assets_ore": current_assets,
            "net_ore": current_bank + current_savings + current_assets - current_loans,
            "liquid_net_ore": current_bank + current_savings - current_loans,
            "monthly_interest_ore": interest_now,
            "monthly_amortization_ore": amortization_now,
        },
        "projection": projection,
        "sensitivity": {
            "rate_delta_pct": rate_delta,
            "monthly_interest_ore": interest_plus_delta,
        },
    }
