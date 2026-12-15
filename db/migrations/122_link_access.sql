-- Link security (core/ats_core/linksec.py): one row per guest open or answer on a review link, with its result.
-- result: ok | expired | revoked | refused (an answer outside the link's scope or a bad body).
-- client: coarse browser family and OS ("Chrome · Windows"); ip_tag: a salted hash of the client IP (never the raw IP).
-- ref: the person's alias on an answer row ("Candidate #02"), never a name. No token and no address are stored here.
-- Rows follow their link (and so their shortlist), like guest_answers: ENABLE + FORCE row security. Idempotent.
CREATE TABLE IF NOT EXISTS link_access (
  id bigserial PRIMARY KEY,
  link_id bigint NOT NULL REFERENCES guest_links(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('open', 'answer')),
  result text NOT NULL CHECK (result IN ('ok', 'expired', 'revoked', 'refused')),
  client text NOT NULL DEFAULT '',
  ip_tag text NOT NULL DEFAULT '',
  ref text,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS link_access_link ON link_access(link_id, id);
ALTER TABLE link_access ENABLE ROW LEVEL SECURITY;
ALTER TABLE link_access FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS link_access_via_link ON link_access;
CREATE POLICY link_access_via_link ON link_access FOR ALL
  USING (link_id IN (SELECT id FROM guest_links)) WITH CHECK (link_id IN (SELECT id FROM guest_links));
-- A reissued link points at the link it replaced (the old one is revoked in the same transaction).
ALTER TABLE guest_links ADD COLUMN IF NOT EXISTS replaces bigint REFERENCES guest_links(id) ON DELETE SET NULL;
