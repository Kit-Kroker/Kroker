-- CR-P3-11 (027 T418): who set a secret reference, and when. The value is never here.
CREATE TABLE secret_ref (
    company_id text NOT NULL,
    ref text NOT NULL,
    kind text NOT NULL,
    masked_credential text,
    set_by text NOT NULL,
    set_at timestamptz NOT NULL,
    PRIMARY KEY (company_id, ref)
);
GRANT ALL PRIVILEGES ON TABLE secret_ref TO kroker_control;
