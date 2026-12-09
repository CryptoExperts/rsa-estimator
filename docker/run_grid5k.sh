#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 3 || $# -gt 5 || ! $1 =~ ^[0-9]*[1-9][0-9]*$ ]]; then
    echo "Usage: $0 NUM_DIGITS {estimation|baseline|comparison} {sizes|timings|all} [N_CANDIDATES [reference|highest]]" >&2
    exit 1
fi

NUM_DIGITS=$1
PROSPECTIVE_SPECIAL_Q=${PROSPECTIVE_SPECIAL_Q:-}
if [[ -n $PROSPECTIVE_SPECIAL_Q ]] && ( (( NUM_DIGITS < 280 )) || [[ ! $PROSPECTIVE_SPECIAL_Q =~ ^[1-9][0-9]*$ ]] ); then
    echo "PROSPECTIVE_SPECIAL_Q requires a positive sample count and a prospective run" >&2
    exit 1
fi

CANDIDATE_COUNT=${4:-1}
DEFAULT_CANDIDATE_ORDER=reference
if (( NUM_DIGITS >= 280 )); then
    if [[ $2:$3 != estimation:sizes ]]; then
        echo "${NUM_DIGITS}-digit prospective runs support only estimation sizes" >&2
        exit 1
    fi
    DEFAULT_CANDIDATE_ORDER=highest
fi
CANDIDATE_ORDER=${5:-$DEFAULT_CANDIDATE_ORDER}
if (( NUM_DIGITS >= 280 )) && [[ $CANDIDATE_ORDER != highest ]]; then
    echo "Prospective runs have no reference polynomial; use highest ranking" >&2
    exit 1
fi
if [[ ! $CANDIDATE_COUNT =~ ^[1-9][0-9]*$ ]]; then
    echo "N_CANDIDATES must be a positive integer" >&2
    exit 1
fi
if [[ $CANDIDATE_ORDER != reference && $CANDIDATE_ORDER != highest ]]; then
    echo "Candidate ranking must be reference or highest" >&2
    exit 1
fi
if [[ $CANDIDATE_COUNT != 1 && $2:$3 != estimation:sizes && $2:$3 != comparison:sizes && $2:$3 != estimation:all && $2:$3 != comparison:all ]]; then
    echo "Multiple candidates require workflow estimation or comparison and mode sizes or all" >&2
    exit 1
fi
if [[ $CANDIDATE_COUNT == 1 && $CANDIDATE_ORDER != reference ]] && (( NUM_DIGITS < 280 )); then
    echo "Candidate ranking requires N_CANDIDATES greater than 1" >&2
    exit 1
fi
case "$2:$3" in
    estimation:sizes) targets=(pipeline) ;;
    estimation:all) targets=(pipeline timings) ;;
    baseline:all) targets=(baseline_sizes baseline_timings) ;;
    comparison:all) targets=(comparison comparison_timings) ;;
    estimation:timings) targets=(timings) ;;
    baseline:sizes) targets=(baseline_sizes) ;;
    baseline:timings) targets=(baseline_timings) ;;
    comparison:sizes) targets=(comparison) ;;
    comparison:timings) targets=(comparison_timings) ;;
    *) echo "Invalid workflow or mode: $2 $3" >&2; exit 1 ;;
esac
if [[ $NUM_DIGITS == 289 ]]; then
    targets=(prospective_960)
elif [[ $NUM_DIGITS == 308 ]]; then
    targets=(prospective)
fi

NAME_IMAGE=${NAME_IMAGE:-rsa-estimator}
WORKDIR_GRID5K=${WORKDIR_GRID5K:-/srv/storage/grdix1@storage6.nancy.grid5000.fr/nbon/workdir/}
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
IMAGE_ARCHIVE="$SCRIPT_DIR/${NAME_IMAGE}.tar.gz"
RUNTIME_UID=$(id -u)

if [[ ! -f $IMAGE_ARCHIVE ]]; then
    echo "Docker image archive not found: $IMAGE_ARCHIVE" >&2
    exit 1
fi

if [[ -n $PROSPECTIVE_SPECIAL_Q ]]; then
    WORKDIR_GRID5K=$(mktemp -d -- "${WORKDIR_GRID5K%/}/prospective-sq${PROSPECTIVE_SPECIAL_Q}-${OAR_JOB_ID:-manual}-XXXXXXXX")
    echo "Prospective workdir: $WORKDIR_GRID5K"
fi

g5k-setup-docker -t
gzip -dc -- "$IMAGE_ARCHIVE" | docker load

container_workdir=/home/estimator/rsa_estimator/workdir
docker_args=(--rm
    --user "$RUNTIME_UID:$(id -g)" \
    --env "NUM_DIGITS=$NUM_DIGITS" \
    --env "HOME=/tmp/rsa-estimator-home-$RUNTIME_UID" \
    --env "UV_CACHE_DIR=/tmp/uv-cache-$RUNTIME_UID" \
    --env "UV_PYTHON_INSTALL_DIR=/tmp/uv-python-$RUNTIME_UID" \
    --env "UV_PROJECT_ENVIRONMENT=/tmp/rsa-estimator-venv-$RUNTIME_UID" \
    -v "$WORKDIR_GRID5K:$container_workdir/")
if [[ -n $PROSPECTIVE_SPECIAL_Q ]]; then
    docker run -i "${docker_args[@]}" "$NAME_IMAGE" bash -es -- \
        "$PROSPECTIVE_SPECIAL_Q" "$container_workdir" "$CANDIDATE_COUNT" "$NUM_DIGITS" <<'BASH'
digits=${4:-308}
if [[ $digits == 289 ]]; then
    source_dir="$PWD/src/benches/prospective/RSA_960"
else
    source_dir="$PWD/src/benches/prospective/RSA_1024"
fi
config_dir="$2/configs"
mkdir -p "$config_dir"
awk -v count="$1" '
    /^[[:space:]]*"n_special_q"[[:space:]]*:[[:space:]]*[0-9]+/ {
        sub(/[0-9]+/, count)
        matches++
    }
    { print }
    END { if (matches != 1) exit 1 }
' "$source_dir/configs/$digits.json5" > "$config_dir/$digits.json5"
exec make pipeline "NUM_DIGITS=$digits" "PATH_WORKDIR=$2" "PATH_CONFIGS=$config_dir" \
    "PATH_CADO_PARAMETERS=$source_dir/reference_parameters" \
    "N_CANDIDATES=$3" CANDIDATE_RANKING=highest
BASH
elif [[ $3 == all ]]; then
    # Separate make invocations preserve ordering even when MAKEFLAGS enables -j.
    docker run "${docker_args[@]}" "$NAME_IMAGE" bash -ec '
        size_target=$1
        timing_target=$2
        shift 2
        make "$size_target" "$@"
        make "$timing_target" "$@"
    ' -- "${targets[@]}" \
        "N_CANDIDATES=$CANDIDATE_COUNT" "CANDIDATE_RANKING=$CANDIDATE_ORDER"
else
    docker run "${docker_args[@]}" "$NAME_IMAGE" make "${targets[@]}" \
        "N_CANDIDATES=$CANDIDATE_COUNT" "CANDIDATE_RANKING=$CANDIDATE_ORDER"
fi
