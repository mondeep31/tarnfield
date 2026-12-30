-- Each browser has its own workspace. Only a hash of its session token is stored.
CREATE TABLE visitors (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  token_hash bytea UNIQUE,  -- Null once the visitor has been away too long: the token stops working
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX visitors_by_day ON visitors (created_at);

-- Workspaces from before this change belong to nobody and can't be opened any more. Their records stay.
ALTER TABLE workspaces ADD visitor bigint REFERENCES visitors;
CREATE INDEX workspaces_by_visitor ON workspaces (visitor, id DESC);

-- What the pipeline produced. Every visitor's samples point at the same rows, so a new workspace costs very little.
CREATE TABLE results (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  sample_hash text UNIQUE,  -- Null for a visitor's own run
  prepared jsonb NOT NULL
);
ALTER TABLE submissions DROP COLUMN prepared, ADD result bigint REFERENCES results;
ALTER TABLE runs DROP COLUMN result, ADD result bigint REFERENCES results;

-- The files of an uploaded submission. The row outlives the files, for the daily limits.
CREATE TABLE uploads (
  folder uuid PRIMARY KEY,
  workspace int NOT NULL,
  submission text NOT NULL,
  bytes bigint NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  UNIQUE (workspace, submission),
  FOREIGN KEY (workspace, submission) REFERENCES submissions
);
CREATE INDEX uploads_by_day ON uploads (created_at);
