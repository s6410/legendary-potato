"""SQLAlchemy-modeller — speglar migrations/001_init.sql."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    kind: Mapped[str] = mapped_column(default="checking")
    currency: Mapped[str] = mapped_column(default="SEK")
    is_active: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[str] = mapped_column(default=now_iso)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str]
    kind: Mapped[str] = mapped_column(default="expense")
    color: Mapped[str | None]
    icon: Mapped[str | None]
    sort_order: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=now_iso)


class ImportFormatProfile(Base):
    __tablename__ = "import_format_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    default_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    file_type: Mapped[str]
    delimiter: Mapped[str | None]
    encoding: Mapped[str | None]
    decimal_separator: Mapped[str] = mapped_column(default=",")
    thousands_separator: Mapped[str | None]
    date_format: Mapped[str] = mapped_column(default="%Y-%m-%d")
    header_row_index: Mapped[int] = mapped_column(default=0)
    invert_sign: Mapped[int] = mapped_column(default=0)
    skip_value: Mapped[str | None]
    column_mapping: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(default=now_iso)


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    profile_id: Mapped[int] = mapped_column(ForeignKey("import_format_profiles.id"))
    filename: Mapped[str | None]
    file_sha256: Mapped[str | None]
    imported_at: Mapped[str] = mapped_column(default=now_iso)
    row_count: Mapped[int] = mapped_column(default=0)
    inserted_count: Mapped[int] = mapped_column(default=0)
    duplicate_count: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="committed")


class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id"))
    booked_date: Mapped[str]
    amount_ore: Mapped[int]
    description_raw: Mapped[str]
    description_norm: Mapped[str]
    balance_ore: Mapped[int | None]
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    category_source: Mapped[str | None]
    applied_rule_id: Mapped[int | None]
    dedup_hash: Mapped[str]
    occurrence_index: Mapped[int] = mapped_column(default=0)
    is_excluded: Mapped[int] = mapped_column(default=0)
    note: Mapped[str | None]
    member: Mapped[str | None]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class CategorizationRule(Base):
    __tablename__ = "categorization_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    match_type: Mapped[str]
    pattern: Mapped[str]
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    priority: Mapped[int] = mapped_column(default=0)
    hit_count: Mapped[int] = mapped_column(default=0)
    origin: Mapped[str] = mapped_column(default="user")
    updated_at: Mapped[str] = mapped_column(default=now_iso)
    created_at: Mapped[str] = mapped_column(default=now_iso)


class TransactionLink(Base):
    __tablename__ = "transaction_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    txn_a_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"))
    txn_b_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"))
    status: Mapped[str] = mapped_column(default="suggested")
    score: Mapped[float | None]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class SavingsAccount(Base):
    __tablename__ = "savings_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    asset_class: Mapped[str] = mapped_column(default="other")
    is_active: Mapped[int] = mapped_column(default=1)
    sort_order: Mapped[int] = mapped_column(default=0)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("savings_accounts.id"))
    target_pct: Mapped[float | None]
    drift_band_pct: Mapped[float | None]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class SavingsSnapshot(Base):
    __tablename__ = "savings_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    savings_account_id: Mapped[int] = mapped_column(ForeignKey("savings_accounts.id"))
    snapshot_date: Mapped[str]
    value_ore: Mapped[int]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class SavingsDeposit(Base):
    __tablename__ = "savings_deposits"
    id: Mapped[int] = mapped_column(primary_key=True)
    savings_account_id: Mapped[int] = mapped_column(ForeignKey("savings_accounts.id"))
    deposit_date: Mapped[str]
    amount_ore: Mapped[int]
    note: Mapped[str | None]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class SavingsPlan(Base):
    __tablename__ = "savings_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    savings_account_id: Mapped[int] = mapped_column(ForeignKey("savings_accounts.id"))
    monthly_amount_ore: Mapped[int]
    start_date: Mapped[str]
    start_value_ore: Mapped[int] = mapped_column(default=0)
    end_date: Mapped[str | None]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class TargetAllocation(Base):
    __tablename__ = "target_allocations"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_class: Mapped[str] = mapped_column(unique=True)
    target_pct: Mapped[float]


class Budget(Base):
    __tablename__ = "budgets"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    amount_ore: Mapped[int]
    valid_from: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class RecurringOverride(Base):
    __tablename__ = "recurring_overrides"
    id: Mapped[int] = mapped_column(primary_key=True)
    description_norm: Mapped[str]
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    status: Mapped[str]


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str | None]


class AccountBalanceSnapshot(Base):
    __tablename__ = "account_balance_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    balance_date: Mapped[str]
    balance_ore: Mapped[int]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class Loan(Base):
    __tablename__ = "loans"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    loan_type: Mapped[str] = mapped_column(default="mortgage")
    interest_rate_pct: Mapped[float] = mapped_column(default=0.0)
    monthly_amortization_ore: Mapped[int] = mapped_column(default=0)
    rate_fixed_until: Mapped[str | None]
    note: Mapped[str | None]
    is_active: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[str] = mapped_column(default=now_iso)


class LoanBalance(Base):
    __tablename__ = "loan_balances"
    id: Mapped[int] = mapped_column(primary_key=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id"))
    balance_date: Mapped[str]
    balance_ore: Mapped[int]
    created_at: Mapped[str] = mapped_column(default=now_iso)


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    asset_type: Mapped[str] = mapped_column(default="home")
    note: Mapped[str | None]
    is_active: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[str] = mapped_column(default=now_iso)


class AssetValueSnapshot(Base):
    __tablename__ = "asset_value_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    value_date: Mapped[str]
    value_ore: Mapped[int]
    created_at: Mapped[str] = mapped_column(default=now_iso)
