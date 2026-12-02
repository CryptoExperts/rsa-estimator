#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$root"

size=${1:-}
case "$size" in
    240|250|260|270) shift ;;
    *) printf 'Expected a record size: 240, 250, 260, or 270.\n' >&2; exit 2 ;;
esac

make_flags=()
run_timings=false
for option in "$@"; do
    case "$option" in
        --dry-run) make_flags=(-n) ;;
        --timings) run_timings=true ;;
        -h|--help)
            printf 'Usage: record_%s.sh [--dry-run] [--timings]\n' "$size"
            printf 'Run the record comparison, optionally followed by two-sided LAS timing benchmarks.\n'
            exit 0
            ;;
        *) printf 'Unknown option: %s\n' "$option" >&2; exit 2 ;;
    esac
done

if [[ -f .env ]]; then
    CADO_BUILD_DIR=$(uv run --locked --env-file .env python -c \
        'import os; print(os.environ.get("CADO_BUILD_DIR", ""))')
fi
if [[ -z ${CADO_BUILD_DIR:-} || ! -d "$CADO_BUILD_DIR" ]]; then
    printf 'Set CADO_BUILD_DIR to the compiled CADO-NFS build directory or run ./install.sh.\n' >&2
    exit 1
fi
build_dir=$(cd -- "$CADO_BUILD_DIR" && pwd -P)

records="$root/src/benches/records"
results="$root/reproducibility_results"
mkdir -p "$results"
run=$(mktemp -d "$results/record_$size-XXXXXXXX")
cat > "$run/.env" <<EOF
CADO_BUILD_DIR=$build_dir
PATH_WORKDIR=$run
PATH_CONFIGS=$records/configs
PATH_CONFIGS_BASELINE=$records/baseline_configs
PATH_CADO_POLYNOMIALS=$records/reference_polynomials
PATH_CADO_PARAMETERS=$records/reference_parameters
PATH_THEORY_DATA=$records/theory_data
EOF

# Use the checked-in record settings independently of local hint tables.
unset PATH_HINT_TABLES
export PYTHONUNBUFFERED=1 MPLBACKEND=Agg

{
    printf 'Results: %s\n' "$run"
    make "${make_flags[@]}" comparison NUM_DIGITS="$size" N_CANDIDATES=1 \
        ENV_FILE="$run/.env" 'UV_RUN=uv run --locked --env-file "$(ENV_FILE)"'

    if "$run_timings"; then
        timing_command=(uv run --locked --env-file "$run/.env"
            python -m rsa_estimator.timings "$size" --workflow comparison --only two-sided)
        printf '%q ' "${timing_command[@]}"
        printf '\n'
        if (( ${#make_flags[@]} == 0 )); then
            "${timing_command[@]}"
        fi
    fi
} 2>&1 | tee "$run/benchmark.log"
