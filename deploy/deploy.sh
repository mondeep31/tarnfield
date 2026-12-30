#!/usr/bin/env bash
# Usage:
#   deploy.sh                 build, start, wait for health; return to the last version if that fails
#   deploy.sh rollback        return to the version before the current one
#   deploy.sh compose ARGS    docker compose for this project at the current version
# Touches only the "tarnfield" Compose project, its images and its own builder.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
env_file=${TARNFIELD_ENV_FILE:-/etc/tarnfield/tarnfield.env}
state=${TARNFIELD_STATE_DIR:-/var/lib/tarnfield}
url=http://127.0.0.1:3200

die() { echo "deploy: $*" >&2; exit 1; }
saved() { cat "$state/$1" 2>/dev/null || true; }

# Each version keeps the compose file it was deployed with, so a rollback restores both.
compose() {
  local tag=$1; shift
  local file="$state/compose-$tag.yaml"
  [[ -f $file ]] || file="$here/compose.yaml"
  TARNFIELD_TAG=$tag docker compose --project-name tarnfield --project-directory "$here" \
    --env-file "$env_file" --file "$file" "$@"
}

start() {
  # Tables first, as their owner. The app's own role can't change them.
  if compose "$1" --profile setup config --services | grep -qx migrate; then
    compose "$1" up --detach --no-build --wait --wait-timeout 120 db || return 1
    compose "$1" --profile setup run --rm --no-deps migrate || return 1
  fi
  compose "$1" up --detach --no-build --remove-orphans --wait --wait-timeout 240 || return 1
  # Through the web server to the API and the database.
  curl --fail --silent --show-error --max-time 10 --retry 5 --retry-all-errors "$url/api/health" >/dev/null || return 1
  # The worker has no health check: make sure it stays up.
  sleep 10
  local id
  id=$(compose "$1" ps --quiet worker)
  [[ -n $id && $(docker inspect --format '{{.State.Status}} {{.RestartCount}}' "$id") == "running 0" ]] ||
    { echo "deploy: the worker isn't staying up" >&2; return 1; }
}

[[ -r $env_file ]] || die "can't read $env_file (see README.md)"
[[ -z $(find -L "$env_file" -perm /077) ]] || die "$env_file is open to other users; run chmod 600"
[[ -d $state && -w $state ]] || die "$state is missing or not writable (see README.md)"
current=$(saved current)
previous=$(saved previous)

if [[ ${1:-} == compose ]]; then
  shift
  compose "${current:-none}" "$@"
  exit
fi
[[ $# -eq 0 || $1 == rollback ]] || die "unknown command: $1"

exec 9>"$state/lock"
flock --nonblock 9 || die "another deploy is running"

if [[ ${1:-} == rollback ]]; then
  [[ -n $previous ]] || die "there is no earlier version"
  start "$previous" || die "$previous did not become healthy; run: $0 compose logs"
  echo "$previous" >"$state/current"
  echo "$current" >"$state/previous"
  echo "deploy: now on $previous"
  exit
fi

(( $(df --output=avail -k "$state" | tail -1) > 8 * 1024 * 1024 )) || die "less than 8 GB of disk free"

tag=$(date -u +%Y%m%d-%H%M%S)-$(git -C "$here" rev-parse --short HEAD 2>/dev/null || echo local)
switching=
finish() {
  local status=$?
  trap - EXIT
  trap '' INT TERM HUP
  docker buildx stop tarnfield >/dev/null 2>&1 || true
  if [[ $status -ne 0 ]]; then
    echo "deploy: $tag failed" >&2
    if [[ -n $switching ]]; then
      compose "$tag" ps --all >&2 || true
      compose "$tag" logs --tail 60 api worker web >&2 || true
      if [[ -n $current ]]; then
        echo "deploy: going back to $current" >&2
        start "$current" || echo "deploy: $current is NOT healthy either; look at it now" >&2
      else
        compose "$tag" stop api worker web || true
      fi
    fi
    rm -f "$state/compose-$tag.yaml"
    docker image rm "tarnfield-api:$tag" "tarnfield-web:$tag" >/dev/null 2>&1 || true
  fi
  exit "$status"
}
trap finish EXIT
trap 'exit 130' INT TERM HUP

cp "$here/compose.yaml" "$state/compose-$tag.yaml"
compose "$tag" config --quiet

# A builder of its own with limits, so a build can't starve the other services on the host.
docker buildx inspect tarnfield >/dev/null 2>&1 ||
  docker buildx create --name tarnfield --driver docker-container \
    --driver-opt memory=4g,cpu-period=100000,cpu-quota=200000,default-load=true >/dev/null
compose "$tag" build --builder tarnfield api web
compose "$tag" pull --policy missing db

if [[ -n $current ]]; then
  "$here/backup.sh" before-deploy
fi

switching=1
start "$tag"
switching=
[[ -z $current ]] || echo "$current" >"$state/previous"
echo "$tag" >"$state/current"
echo "deploy: now on $tag"

# Keep the current and previous versions; remove older ones of ours.
docker image ls --format '{{.Repository}}:{{.Tag}}' | { grep -E '^tarnfield-(api|web):' || true; } |
  while read -r image; do
    old=${image#*:}
    [[ $old == "$tag" || $old == "$current" ]] && continue
    docker image rm "$image" >/dev/null || true
    rm -f "$state/compose-$old.yaml"
  done
docker buildx prune --builder tarnfield --force --max-used-space 4gb >/dev/null 2>&1 || true
