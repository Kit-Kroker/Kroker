-- CR-P3-13 option 1 (027 T426): what an artifact row says, recorded by the publish step.
ALTER TABLE system.board_artifact_version ADD COLUMN title text;
ALTER TABLE system.board_artifact_version ADD COLUMN kind text;
ALTER TABLE system.board_artifact_version ADD COLUMN approved_by text;
ALTER TABLE system.board_artifact_version ADD COLUMN soft_score double precision;
ALTER TABLE system.board_artifact_version ADD COLUMN decided_at timestamptz;
