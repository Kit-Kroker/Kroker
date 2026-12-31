-- CR-P3-08 (027 T412): a project keeps its settings. An absent key reads as its default.
ALTER TABLE project ADD COLUMN settings jsonb NOT NULL DEFAULT '{}';
