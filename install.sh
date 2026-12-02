#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
cd "$root"

if (( $# > 1 )); then
    printf 'Usage: %s [build-jobs]\n' "$0" >&2
    exit 2
fi

jobs=${1:-$(getconf _NPROCESSORS_ONLN)}
if [[ ! "$jobs" =~ ^[1-9][0-9]*$ ]]; then
    printf 'Build jobs must be a positive integer.\n' >&2
    exit 2
fi

for command in git make cmake uv; do
    if ! command -v "$command" >/dev/null; then
        printf 'Required command not found: %s\n' "$command" >&2
        exit 1
    fi
done

git submodule update --init --recursive

cado_build_dir=$(
    set -e
    cd "$root/cado-nfs"
    # Match the 64-bit relation and index widths used by the benchmark image.
    export FLAGS_SIZE="${FLAGS_SIZE:--DSIZEOF_P_R_VALUES=8 -DSIZEOF_INDEX=8}"
    export NO_PYTHON_CHECK=1
    make cmake >&2
    make -j "$jobs" all fake_rels >&2

    build_dir=$(make -s --no-print-directory show | sed -n 's/^build_tree="\(.*\)"$/\1/p')
    if [[ -z "$build_dir" ]]; then
        printf 'Could not determine the CADO-NFS build directory.\n' >&2
        exit 1
    fi
    cd -- "$build_dir"
    pwd -P
)

# Replace CADO_BUILD_DIR and drop the obsolete CADO_DIR from older installs.
env_file=$(mktemp "$root/.env.XXXXXXXX")
trap 'rm -f -- "$env_file"' EXIT
if [[ -f .env ]]; then
    awk '!/^[[:space:]]*(export[[:space:]]+)?CADO_(DIR|BUILD_DIR)[[:space:]]*=/' .env > "$env_file"
fi
printf 'CADO_BUILD_DIR=%s\n' "$cado_build_dir" >> "$env_file"
mv -- "$env_file" .env
trap - EXIT

make setup
