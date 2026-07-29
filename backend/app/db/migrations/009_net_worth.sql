-- Nettoförmögenhet: manuella kontosaldon, lån och lånesaldon.

-- Manuella saldoögonblicksbilder för transaktionskonton (komplement till
-- transactions.balance_ore för exporter utan saldokolumn).
CREATE TABLE account_balance_snapshots (
    id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    balance_date TEXT NOT NULL,
    balance_ore INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(account_id, balance_date)
);
CREATE INDEX idx_abs_account ON account_balance_snapshots(account_id);

-- Lån (bolån m.m.). Ränta i procent per år (REAL, som target_pct), belopp i ören.
CREATE TABLE loans (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    loan_type TEXT NOT NULL DEFAULT 'mortgage',
    interest_rate_pct REAL NOT NULL DEFAULT 0,
    monthly_amortization_ore INTEGER NOT NULL DEFAULT 0,
    rate_fixed_until TEXT,
    note TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Skuldsaldo per datum. En extraamortering registreras som en ny ögonblicksbild.
CREATE TABLE loan_balances (
    id INTEGER PRIMARY KEY,
    loan_id INTEGER NOT NULL REFERENCES loans(id) ON DELETE CASCADE,
    balance_date TEXT NOT NULL,
    balance_ore INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(loan_id, balance_date)
);
CREATE INDEX idx_loan_balances_loan ON loan_balances(loan_id);
