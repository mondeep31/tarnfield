# Running Tarnfield on a server

One Ubuntu host with Docker, nginx and cloudflared:

    Cloudflare -> cloudflared -> nginx 127.0.0.1:3280 -> web 127.0.0.1:3200 -> API -> Postgres
                                                                        worker -> Postgres, Claude API

Everything runs in the Compose project `tarnfield`. Only the web port is published, and only on the host itself.
Only the worker is given the model key. The API and the database have no route to the internet.

## First deploy

As the user who will deploy (a member of the `docker` group):

    sudo install -d -o "$USER" -g "$USER" -m 700 /etc/tarnfield /var/lib/tarnfield /var/backups/tarnfield
    install -m 600 deploy/.env.example /etc/tarnfield/tarnfield.env
    openssl rand -hex 24                 # for POSTGRES_PASSWORD, and again for APP_DB_PASSWORD
    nano /etc/tarnfield/tarnfield.env    # fill in the key and both passwords
    ss -ltn | grep -E ':(3200|3280)\b'   # must print nothing
    deploy/deploy.sh

Then nginx. The site listens on a loopback port of its own, so it can't take requests meant for another site:

    sudo install -m 644 deploy/nginx-tarnfield.conf /etc/nginx/sites-available/tarnfield.conf
    sudo ln -s ../sites-available/tarnfield.conf /etc/nginx/sites-enabled/tarnfield.conf
    sudo nginx -t                        # go on only if this passes; otherwise remove the link
    sudo systemctl reload nginx
    curl -si -H 'Host: tarnfield.mondeep.xyz' http://127.0.0.1:3280/api/health

To undo: `sudo rm /etc/nginx/sites-enabled/tarnfield.conf && sudo nginx -t && sudo systemctl reload nginx`.

Then a tunnel of its own, so that no other site on this host has to restart:

    cloudflared tunnel create tarnfield      # prints the tunnel's ID and writes ~/.cloudflared/ID.json
    sudo install -d /etc/cloudflared-tarnfield
    sudo install -m 600 ~/.cloudflared/ID.json /etc/cloudflared-tarnfield/

`/etc/cloudflared-tarnfield/config.yml`:

    tunnel: ID
    credentials-file: /etc/cloudflared-tarnfield/ID.json
    ingress:
      - hostname: tarnfield.mondeep.xyz
        service: http://127.0.0.1:3280
      - service: http_status:404

Run it as a systemd service, `cloudflared-tarnfield`, with
`cloudflared --no-autoupdate --config /etc/cloudflared-tarnfield/config.yml tunnel run`.

For DNS, add a proxied CNAME in Cloudflare from `tarnfield` to `ID.cfargotunnel.com`. Don't use `cloudflared tunnel route dns`
unless its login covers this domain: with a login for another domain it creates the record there instead.
To undo: `sudo systemctl disable --now cloudflared-tarnfield` and delete the DNS record.

Last, nightly backups, in `/etc/cron.d/tarnfield-backup` (replace USER and the path):

    15 2 * * * USER /srv/tarnfield/deploy/backup.sh 2>&1 | logger -t tarnfield-backup

## Add an account or change its password

    deploy/deploy.sh compose --profile setup run --rm --no-deps migrate python -m server.accounts someone@example.com

It asks for the password twice without showing it. Changing a password signs that account out everywhere. Nobody can sign in until there is an account.

## Update

    git pull --ff-only && deploy/deploy.sh

This builds with limited CPU and memory, backs up the database, switches, and waits for health. If the new version isn't
healthy it goes back to the last one and exits with an error. Expect a few seconds of downtime. It is safe to run again.

## Deploy on push

A push to `main` by the repository's owner runs the tests on GitHub's machines. If they pass, the `release` job in
`.github/workflows/ci.yml` runs the update above on this server, through a self-hosted runner used by this repository only.

A runner on a public repository is a risk: a pull request can rewrite the workflow and ask to run here, and the runner's
user can use Docker, which amounts to control of the host. So the server checks for itself before any job starts:

    sudo install -m 755 -o root -g root deploy/runner-guard.sh /usr/local/bin/tarnfield-runner-guard.sh
    # in the runner's folder, after config.sh --labels tarnfield-deploy --no-default-labels
    echo "ACTIONS_RUNNER_HOOK_JOB_STARTED=/usr/local/bin/tarnfield-runner-guard.sh" >> .env

The installed copy is the one that counts, so a change to `runner-guard.sh` has to be installed by hand. On a public
repository, also set Actions to require approval for all outside contributors.

To stop deploying on push: `sudo ./svc.sh stop` in the runner's folder.

## Roll back

    deploy/deploy.sh rollback

The code goes back; the database does not. If the newer version changed the tables, restore the `before-deploy` dump too.

## Check health

    curl -s http://127.0.0.1:3200/api/health
    deploy/deploy.sh compose ps
    deploy/deploy.sh compose logs --tail 100 api worker
    ls -lt /var/backups/tarnfield | head -3      # the newest should be under a day old
    journalctl -t tarnfield-backup -n 5

## Check the record

    deploy/deploy.sh compose logs --no-log-prefix api worker > /tmp/tarnfield.log
    deploy/deploy.sh compose --profile setup run --rm --no-deps -T migrate python -m server.record --log - < /tmp/tarnfield.log

This recomputes every chain, and compares the newest hashes written to the log with the database. The second part finds
entries that were cut off the end. Docker keeps about 30 MB of log per service, on the same server: copy it away with the backups.

## Backups and restore

`backup.sh` keeps 14 nightly dumps, and 5 taken before deploys. **They are on the same disk as the database, so losing
the server loses both. Nothing here copies them away: arrange that**, for example a nightly pull from another machine:

    rsync -a SERVER:/var/backups/tarnfield/ ~/tarnfield-backups/

Uploaded files are not in the backup. They are deleted anyway once a visitor has been away for a week.
On a new server, run `deploy/deploy.sh` once before restoring: the dump refers to a role that it creates.

To restore, load the dump next to the live database, then swap the names. The old data stays until you drop it.

    dc="deploy/deploy.sh compose"
    $dc exec -T db createdb -U tarnfield restored
    $dc exec -T db pg_restore -U tarnfield -d restored --exit-on-error --single-transaction < /var/backups/tarnfield/FILE.dump
    $dc stop web api worker
    $dc exec -T db psql -U tarnfield -d postgres -v ON_ERROR_STOP=1 \
      -c 'ALTER DATABASE tarnfield RENAME TO replaced' -c 'ALTER DATABASE restored RENAME TO tarnfield'
    $dc up -d --no-build --wait
    # When you're satisfied: $dc exec -T db dropdb -U tarnfield replaced

## Rotate the model key

1. Create a new key in the Claude Console and put it in `/etc/tarnfield/tarnfield.env`.
2. `deploy/deploy.sh compose up -d --no-build worker` replaces the worker.
3. Prepare one submission again to prove the new key works, then delete the old key in the Console.

`APP_DB_PASSWORD` changes with the next deploy. For the owner's `POSTGRES_PASSWORD`, run `ALTER ROLE tarnfield PASSWORD '...'` with `psql` in the `db` container first, then change
the env file and run `deploy/deploy.sh compose up -d --no-build`.
