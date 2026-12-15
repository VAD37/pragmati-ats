-- Reads that look events up by name (lock warnings per list, withdrawn people per shortlist, metrics, dead-link info) scanned the
-- whole table. Every list read adds a row, so on a long-running demo node that scan grows all day. An index on the name keeps each
-- lookup to the rows of that one kind.
CREATE INDEX IF NOT EXISTS events_name ON events (name, id);
