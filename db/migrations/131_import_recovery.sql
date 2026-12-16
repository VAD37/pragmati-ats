SET LOCAL app.role = 'admin';
-- Claims are local to a source. A run item, not its display filename, owns the receipt.
ALTER TABLE intake_items ADD COLUMN source text NOT NULL DEFAULT 'jobboard',
    ADD COLUMN run_item_id bigint UNIQUE REFERENCES run_items(id);
-- The old route only dispatched after setting run_id. Null claims never ran.
DELETE FROM intake_items WHERE run_id IS NULL;
UPDATE intake_items i SET source = r.source FROM runs r WHERE r.id=i.run_id AND r.source IS NOT NULL;
ALTER TABLE intake_items DROP CONSTRAINT intake_items_pkey,
    ADD PRIMARY KEY (job_id, source, item_key), ALTER COLUMN run_id SET NOT NULL;

-- Before this migration the document could commit before the receipt. Repair only
-- unambiguous pairs. Keep ambiguous claims with documents to avoid replaying them.
UPDATE run_items x SET cv_id=d.id, stage='scored', ingest=d.ingest
FROM cv_documents d, runs r
WHERE x.run_id=r.id AND r.kind='upload' AND d.run_id=x.run_id AND d.filename=x.filename
  AND x.stage<>'scored' AND r.status IN ('queued','running')
  AND (SELECT count(*) FROM run_items y WHERE y.run_id=x.run_id AND y.filename=x.filename)=1
  AND (SELECT count(*) FROM cv_documents v WHERE v.run_id=x.run_id AND v.filename=x.filename)=1;
DELETE FROM intake_items i WHERE EXISTS (
    SELECT 1 FROM run_items x WHERE x.run_id=i.run_id AND x.filename=i.filename AND x.stage<>'scored'
) AND NOT EXISTS (
    SELECT 1 FROM cv_documents d WHERE d.run_id=i.run_id AND d.filename=i.filename
) AND NOT EXISTS (
    SELECT 1 FROM run_items x WHERE x.run_id=i.run_id AND x.filename=i.filename AND x.stage='scored'
);
