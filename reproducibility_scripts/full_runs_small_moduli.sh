#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$root"

if [[ ! -f .env && -z ${CADO_BUILD_DIR:-} && ${1:-} != --notebook-only && ${1:-} != --help && ${1:-} != -h ]]; then
    printf 'Missing .env. Run ./install.sh first.\n' >&2
    exit 1
fi

env_args=()
if [[ -f .env && ${1:-} != --notebook-only ]]; then
    env_args=(--env-file .env)
fi
exec uv run --locked --group notebook "${env_args[@]}" full_run_small_moduli "$@"
