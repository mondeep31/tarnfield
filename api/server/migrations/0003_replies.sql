-- A broker's reply adds files to a submission, which is then prepared again.
ALTER TABLE submissions
  ADD before bigint REFERENCES results,  -- The result when the latest reply arrived, to show what the reply changed
  ADD replied_at timestamptz;

-- After a reply there can be more to ask, so a submission can have several emails.
ALTER TABLE emails DROP CONSTRAINT emails_pkey;
ALTER TABLE emails ADD id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY;
CREATE INDEX emails_by_submission ON emails (workspace, submission, id DESC);
