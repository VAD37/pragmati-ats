-- Security review 3 (docs/reviews/security-app-15dec.md): M5 Grafana's SQL role, M1 typed text in stored summaries, and dead
-- review-link mail.

-- M5. The two definer functions read and write past pod RLS. Only the app may call them; Postgres grants EXECUTE to PUBLIC by
-- default, which included grafana_ro (anonymous Grafana viewers can post their own SQL).
REVOKE EXECUTE ON FUNCTION candidate_submittals(bigint) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION cancel_other_submittals(bigint, bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION candidate_submittals(bigint) TO ats_app;
GRANT EXECUTE ON FUNCTION cancel_other_submittals(bigint, bigint) TO ats_app;

-- M5. Grafana's role: a heavy query is cut at 5 s, an idle open transaction at 10 s, and it holds at most 6 connections
-- (Postgres on the node allows 40), so anonymous dashboard SQL cannot stall the app's database.
ALTER ROLE grafana_ro SET statement_timeout = '5s';
ALTER ROLE grafana_ro SET idle_in_transaction_session_timeout = '10s';
ALTER ROLE grafana_ro CONNECTION LIMIT 6;

-- M1. Events stored before this change carry the words a visitor typed in their one-line summary (Grafana's tv_events and the
-- Inspector read it). Rewrite those sentences the way telemetry/events.py now writes them; the props keep the words for ops.
UPDATE events SET summary = regexp_replace(summary, ': ".*$', ', with a reason') WHERE name = 'band.overridden' AND summary ~ ': "';
UPDATE events SET summary = regexp_replace(summary, ' paused AI on this site: .*$', ' paused AI on this site')
  WHERE name = 'ai.off' AND summary ~ ' paused AI on this site: ';
UPDATE events SET summary = regexp_replace(summary, ' more AI allowance: ".*$', ' more AI allowance, with a reason')
  WHERE name = 'allowance.requested' AND summary ~ ' more AI allowance: "';
UPDATE events SET summary = regexp_replace(summary, ' more AI allowance: ".*$', ' more AI allowance, with a note')
  WHERE name = 'allowance.declined' AND summary ~ ' more AI allowance: "';
UPDATE events SET summary = regexp_replace(summary, '^(Support update on [^:]*): .*$', '\1') WHERE name = 'support.ticket_updated';

-- Low. A review-link mail that dies (13 failed tries, or revoked before it went out) keeps no live key: the link (url), the
-- texts that hold it (body, html) leave the row; the masked copy (`view`) stays for the sender. Such a row cannot be put back
-- in the queue (it would mail an empty message): the reviewer needs a reissued link.
CREATE OR REPLACE FUNCTION outbox_dead_mail_keyless() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.kind = 'review_link' THEN
    IF NEW.status = 'dead' THEN
      NEW.payload := NEW.payload - 'url' - 'body' - 'html';
    ELSIF TG_OP = 'UPDATE' AND OLD.status = 'dead' AND NEW.status = 'pending' AND NOT (NEW.payload ? 'url') THEN
      NEW.status := 'dead';
      NEW.last_error := 'link key removed: reissue the link';
    END IF;
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS outbox_dead_mail_keyless ON outbox;
CREATE TRIGGER outbox_dead_mail_keyless BEFORE INSERT OR UPDATE ON outbox FOR EACH ROW EXECUTE FUNCTION outbox_dead_mail_keyless();
UPDATE outbox SET payload = payload - 'url' - 'body' - 'html' WHERE kind = 'review_link' AND status = 'dead';
