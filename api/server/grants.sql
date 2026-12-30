-- What the running app may do. It owns nothing, so it can't change tables or switch triggers off.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_role;
GRANT USAGE ON SCHEMA public TO app_role;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO app_role;
-- History can be added to and nothing else
GRANT INSERT ON record, corrections, emails, decisions TO app_role;
GRANT INSERT, UPDATE ON visitors, workspaces, submissions, runs, uploads TO app_role;
GRANT INSERT, UPDATE, DELETE ON item_statuses TO app_role;
-- Deleted along with a visitor's files
GRANT INSERT, DELETE ON results, run_steps TO app_role
