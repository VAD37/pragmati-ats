-- Includes settled charges and outstanding attempts. runs.cost_usd remains reported usage only.
ALTER TABLE runs ADD COLUMN committed_microusd integer NOT NULL DEFAULT 0
  CHECK (committed_microusd BETWEEN 0 AND 99000),
  ADD COLUMN screening_blocked boolean NOT NULL DEFAULT false;
-- A run already in progress during the upgrade has no reliable record of pending requests.
UPDATE runs SET screening_blocked = true WHERE status = 'running';
