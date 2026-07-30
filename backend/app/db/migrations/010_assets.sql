-- Övriga tillgångar (bostad, fordon m.m.) med manuella värdesnapshots.
-- Samma mönster som loans + loan_balances.
CREATE TABLE assets (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    asset_type TEXT NOT NULL DEFAULT 'home',
    note TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE asset_value_snapshots (
    id INTEGER PRIMARY KEY,
    asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    value_date TEXT NOT NULL,
    value_ore INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(asset_id, value_date)
);
CREATE INDEX idx_avs_asset ON asset_value_snapshots(asset_id);
