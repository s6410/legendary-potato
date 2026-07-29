-- Regelursprung: 'user' (skapade av användaren) eller 'builtin' (standardregler).
-- Inbyggda regler appliceras alltid efter användarens egna.
ALTER TABLE categorization_rules ADD COLUMN origin TEXT NOT NULL DEFAULT 'user';
