-- People sign in with an email address and a password. Only a slow, salted hash of the password is kept.
CREATE TABLE accounts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email text NOT NULL UNIQUE CHECK (email = lower(email)),
  password_hash text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Sessions from before this change were opened without signing in, so they end here.
ALTER TABLE visitors ADD account bigint REFERENCES accounts;
UPDATE visitors SET token_hash = NULL;
ALTER TABLE visitors ADD CHECK (token_hash IS NULL OR account IS NOT NULL);
