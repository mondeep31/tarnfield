#!/usr/bin/env bash
# Runs on the server before every job, outside the reach of any workflow file. See "Deploy on push" in README.md.
# A pull request can change the workflow, but it can't change this.
set -euo pipefail

allow() { [[ ${!1:-} == "$2" ]] || { echo "::error::Refused: $1 is '${!1:-}', not '$2'"; exit 1; }; }

allow GITHUB_REPOSITORY mondeep31/tarnfield
allow GITHUB_EVENT_NAME push
allow GITHUB_REF refs/heads/main
allow GITHUB_ACTOR mondeep31
allow GITHUB_TRIGGERING_ACTOR mondeep31
allow GITHUB_WORKFLOW_REF mondeep31/tarnfield/.github/workflows/ci.yml@refs/heads/main
