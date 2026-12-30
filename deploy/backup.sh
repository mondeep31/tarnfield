#!/usr/bin/env bash
# Dumps the database to $TARNFIELD_BACKUP_DIR and keeps the newest 14 nightly and 5 before-deploy dumps.
# These files sit on the same disk as the database. Copy them to another machine: see README.md.
set -euo pipefail
umask 077

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
dir=${TARNFIELD_BACKUP_DIR:-/var/backups/tarnfield}
kind=${1:-nightly}
case $kind in
  nightly) keep=14 ;;
  before-deploy) keep=5 ;;
  *) echo "usage: backup.sh [nightly|before-deploy]" >&2; exit 2 ;;
esac

file="$dir/$kind-$(date -u +%Y%m%d-%H%M%S).dump"
trap 'rm -f "$file.part"' EXIT
"$here/deploy.sh" compose exec -T db pg_dump --username tarnfield --format custom tarnfield >"$file.part"
# Reading the contents back catches a truncated dump before older ones are removed.
"$here/deploy.sh" compose exec -T db pg_restore --list <"$file.part" >/dev/null
mv "$file.part" "$file"

find "$dir" -maxdepth 1 -name "$kind-*.dump" | sort -r | tail -n "+$((keep + 1))" | while read -r old; do rm -f "$old"; done
echo "backup: $file ($(du -h "$file" | cut -f1))"
