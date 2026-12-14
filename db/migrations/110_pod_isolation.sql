-- Pod isolation in the database. app.pod is set per transaction (SET LOCAL) next to app.role.
-- Empty = not pod-scoped (every pod). A pod-scoped role with no pod gets a sentinel that matches nothing.
CREATE POLICY jobs_pod ON jobs AS RESTRICTIVE FOR ALL
  USING (coalesce(current_setting('app.pod', true), '') = '' OR pod_id = current_setting('app.pod', true))
  WITH CHECK (coalesce(current_setting('app.pod', true), '') = '' OR pod_id = current_setting('app.pod', true));

-- guest links and answers follow their shortlist (so a pod lead cannot revoke another pod's link)
ALTER TABLE guest_links ENABLE ROW LEVEL SECURITY; ALTER TABLE guest_links FORCE ROW LEVEL SECURITY;
CREATE POLICY guest_links_via_sl ON guest_links FOR ALL
  USING (shortlist_id IN (SELECT id FROM shortlists)) WITH CHECK (shortlist_id IN (SELECT id FROM shortlists));
ALTER TABLE guest_answers ENABLE ROW LEVEL SECURITY; ALTER TABLE guest_answers FORCE ROW LEVEL SECURITY;
CREATE POLICY guest_answers_via_link ON guest_answers FOR ALL
  USING (link_id IN (SELECT id FROM guest_links)) WITH CHECK (link_id IN (SELECT id FROM guest_links));

-- Cross-pod facts the lock needs: which statuses OTHER pods hold on a person. Definer functions read past pod RLS and
-- return nothing but status + pod id (no job, no client). They run as system for the statement, then restore the caller's settings.
CREATE FUNCTION candidate_submittals(cid bigint) RETURNS TABLE(id bigint, status text, pod_id text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE r text := coalesce(current_setting('app.role', true), ''); p text := coalesce(current_setting('app.pod', true), '');
BEGIN
  PERFORM set_config('app.role', 'admin', true); PERFORM set_config('app.pod', '', true);
  RETURN QUERY SELECT s.id, s.status, s.pod_id FROM submittals s WHERE s.candidate_id = cid;
  PERFORM set_config('app.role', r, true); PERFORM set_config('app.pod', p, true);
END $$;

-- PLACED cancels every other open submittal of that person, in every pod. Idempotent.
CREATE FUNCTION cancel_other_submittals(cid bigint, keep bigint) RETURNS int
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE r text := coalesce(current_setting('app.role', true), ''); p text := coalesce(current_setting('app.pod', true), ''); n int;
BEGIN
  PERFORM set_config('app.role', 'admin', true); PERFORM set_config('app.pod', '', true);
  UPDATE submittals SET status = 'CANCELLED' WHERE candidate_id = cid AND id <> keep AND status NOT IN ('PLACED', 'CANCELLED', 'WITHDRAWN', 'REJECTED');
  GET DIAGNOSTICS n = ROW_COUNT;
  PERFORM set_config('app.role', r, true); PERFORM set_config('app.pod', p, true);
  RETURN n;
END $$;
