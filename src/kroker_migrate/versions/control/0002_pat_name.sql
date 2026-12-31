-- CR-P3-07 (027 T410): a personal access token is listed by its name and its age.
-- No install has a pat row yet (no version before this one could make one), so no default.
ALTER TABLE pat ADD COLUMN name text NOT NULL;
ALTER TABLE pat ADD COLUMN created_at timestamptz NOT NULL;
