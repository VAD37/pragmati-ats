-- Scope new clearances to the observed findings. Earlier clearances have no recorded scope and require a new review.
ALTER TABLE integrity_reviews ADD COLUMN finding_scope text;
