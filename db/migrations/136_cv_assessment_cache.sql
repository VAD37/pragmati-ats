-- Locate saved assessments during erasure, including assessments made under older configurations.
CREATE TABLE IF NOT EXISTS cv_assessment_cache (
    cv_id bigint NOT NULL REFERENCES cv_documents(id) ON DELETE CASCADE,
    cache_key text NOT NULL,
    PRIMARY KEY (cv_id, cache_key)
);
ALTER TABLE cv_assessment_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE cv_assessment_cache FORCE ROW LEVEL SECURITY;
CREATE POLICY cv_assessment_cache_via_cv ON cv_assessment_cache FOR ALL
    USING (cv_id IN (SELECT id FROM cv_documents))
    WITH CHECK (cv_id IN (SELECT id FROM cv_documents));
