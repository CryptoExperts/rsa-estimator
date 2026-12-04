#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 3 || $# -gt 5 || ! $1 =~ ^[0-9]*[1-9][0-9]*$ ]]; then
    echo "Usage: $0 NUM_DIGITS {estimation|baseline|comparison} {sizes|timings} [N_CANDIDATES [reference|highest]]" >&2
    exit 1
fi

NUM_DIGITS=$1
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
if [[ $CANDIDATE_COUNT != 1 && $2:$3 != estimation:sizes && $2:$3 != comparison:sizes ]]; then
    echo "Multiple candidates require workflow estimation or comparison and mode sizes" >&2
    exit 1
fi
if [[ $CANDIDATE_COUNT == 1 && $CANDIDATE_ORDER != reference ]] && (( NUM_DIGITS < 280 )); then
    echo "Candidate ranking requires N_CANDIDATES greater than 1" >&2
    exit 1
fi
case "$2:$3" in
    estimation:sizes) targets=(pipeline) ;;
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

g5k-setup-docker -t
gzip -dc -- "$IMAGE_ARCHIVE" | docker load

docker run --rm \
    --user "$RUNTIME_UID:$(id -g)" \
    --env "NUM_DIGITS=$NUM_DIGITS" \
    --env "HOME=/tmp/rsa-estimator-home-$RUNTIME_UID" \
    --env "UV_CACHE_DIR=/tmp/uv-cache-$RUNTIME_UID" \
    --env "UV_PYTHON_INSTALL_DIR=/tmp/uv-python-$RUNTIME_UID" \
    --env "UV_PROJECT_ENVIRONMENT=/tmp/rsa-estimator-venv-$RUNTIME_UID" \
    -v "$WORKDIR_GRID5K:/home/estimator/rsa_estimator/workdir/" \
    "$NAME_IMAGE" make "${targets[@]}" \
    "N_CANDIDATES=$CANDIDATE_COUNT" "CANDIDATE_RANKING=$CANDIDATE_ORDER"
