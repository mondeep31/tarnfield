-- A reset opens a new workspace. Nothing in an earlier one is deleted.
CREATE TABLE workspaces (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  opened_at timestamptz NOT NULL DEFAULT now(),
  events_at_start int NOT NULL DEFAULT 0  -- Any more than this and there is something to reset
);

CREATE TABLE submissions (
  workspace int NOT NULL REFERENCES workspaces,
  id text NOT NULL,
  received_at timestamptz NOT NULL,
  -- Where the file is between people. "preparing" and "failed" come from its latest run.
  stage text NOT NULL CHECK (stage IN ('assistant', 'broker', 'ready', 'referred', 'decided')),
  owner text NOT NULL,
  files text[] NOT NULL,
  prepared jsonb,
  PRIMARY KEY (workspace, id)
);

CREATE TABLE runs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace int NOT NULL,
  submission text NOT NULL,
  state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued', 'running', 'done', 'failed')),
  requested_by text NOT NULL,
  requested_at timestamptz NOT NULL DEFAULT now(),
  attempts int NOT NULL DEFAULT 0,
  heartbeat_at timestamptz,
  finished_at timestamptz,
  error text,
  result jsonb,
  FOREIGN KEY (workspace, submission) REFERENCES submissions
);
CREATE UNIQUE INDEX one_active_run ON runs (workspace, submission) WHERE state IN ('queued', 'running');
CREATE INDEX runs_by_submission ON runs (workspace, submission, id DESC);
CREATE INDEX runs_by_day ON runs (requested_at);

CREATE TABLE run_steps (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run bigint NOT NULL REFERENCES runs,
  attempt int NOT NULL,
  step jsonb NOT NULL
);
CREATE INDEX run_steps_by_run ON run_steps (run, attempt, id);

CREATE TABLE item_statuses (
  workspace int NOT NULL,
  submission text NOT NULL,
  item text NOT NULL,
  status text NOT NULL CHECK (status IN ('asked', 'acknowledged')),
  by text NOT NULL,
  PRIMARY KEY (workspace, submission, item),
  FOREIGN KEY (workspace, submission) REFERENCES submissions
);

CREATE TABLE corrections (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace int NOT NULL,
  submission text NOT NULL,
  fact text NOT NULL,
  was text NOT NULL,
  value text NOT NULL,
  by text NOT NULL,
  at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (workspace, submission) REFERENCES submissions
);
CREATE INDEX corrections_by_submission ON corrections (workspace, submission, fact, id DESC);

CREATE TABLE emails (
  workspace int NOT NULL,
  submission text NOT NULL,
  asked_about text[] NOT NULL,
  body text NOT NULL,
  sent_by text NOT NULL,
  sent_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace, submission),
  FOREIGN KEY (workspace, submission) REFERENCES submissions
);

CREATE TABLE decisions (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  workspace int NOT NULL,
  submission text NOT NULL,
  action text NOT NULL CHECK (action IN ('quote', 'decline', 'refer')),
  by text NOT NULL,
  role text NOT NULL,
  reason text NOT NULL,
  note text NOT NULL,
  referred_to text,
  agreed boolean,
  at timestamptz NOT NULL,
  FOREIGN KEY (workspace, submission) REFERENCES submissions
);
-- The last line of defence if the application's own checks are ever wrong.
CREATE UNIQUE INDEX one_final_decision ON decisions (workspace, submission) WHERE action <> 'refer';

CREATE TABLE record (
  workspace int NOT NULL,
  submission text NOT NULL,
  seq int NOT NULL,
  at timestamptz NOT NULL,
  actor text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('Received', 'Prepared', 'Failed', 'Corrected', 'Sent', 'Handed over', 'Acknowledged', 'Decided')),
  text text NOT NULL,
  detail jsonb NOT NULL,
  prev text NOT NULL,
  hash text NOT NULL,
  PRIMARY KEY (workspace, submission, seq),
  FOREIGN KEY (workspace, submission) REFERENCES submissions
);

CREATE FUNCTION refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only: % refused', TG_TABLE_NAME, TG_OP;
END $$;

CREATE TRIGGER append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON record FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();
CREATE TRIGGER append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON corrections FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();
CREATE TRIGGER append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON emails FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();
CREATE TRIGGER append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON decisions FOR EACH STATEMENT EXECUTE FUNCTION refuse_change();
