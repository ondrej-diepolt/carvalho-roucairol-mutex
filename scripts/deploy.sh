#!/usr/bin/env bash
# Copy the project to another machine over ssh and install it there into .venv.
# Run it again after every code change. Needs passwordless ssh (ssh-copy-id) and Python 3.11+
# with venv on the target.
# Usage: scripts/deploy.sh <user@host> [<directory on the target>]   (default: dsva)
set -euo pipefail
source "$(dirname "$0")/common.sh"
if [ $# -lt 1 ]; then echo "usage: $0 <user@host> [<directory>]" >&2; exit 2; fi
TARGET=$1
DIR=${2:-dsva}

echo "copying the project to $TARGET:~/$DIR"
tar -C "$ROOT" -czf - \
    --exclude=.git --exclude=.venv --exclude=logs --exclude=.claude --exclude=.vscode \
    --exclude=AGENTS.md --exclude=CLAUDE.md \
    --exclude=__pycache__ --exclude='*.egg-info' --exclude=.pytest_cache --exclude=.ruff_cache \
    . | ssh "$TARGET" "rm -rf '$DIR/src' '$DIR/scripts' && mkdir -p '$DIR' && tar -xzf - -C '$DIR'"

echo "installing it into $DIR/.venv"
ssh "$TARGET" "cd '$DIR' && { [ -x .venv/bin/python ] || python3 -m venv .venv; } \
    && .venv/bin/pip install --quiet --disable-pip-version-check -e . \
    && .venv/bin/python -c 'import cr_mutex; print(\"installed:\", cr_mutex.__file__)'"
