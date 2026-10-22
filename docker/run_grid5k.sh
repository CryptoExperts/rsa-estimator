#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 3 || ! $1 =~ ^[0-9]*[1-9][0-9]*$ ]]; then
    echo "Usage: $0 NUM_DIGITS {pipeline|baseline} {pipeline|timings}" >&2
    exit 1
fi

NUM_DIGITS=$1
case "$2:$3" in
    pipeline:pipeline) targets=(pipeline) ;;
    pipeline:timings) targets=(las_2_sided las_1_sided) ;;
    baseline:pipeline) targets=(baseline_report) ;;
    baseline:timings) targets=(baseline_las_2_sided baseline_las_1_sided) ;;
    *) echo "Invalid workflow or mode: $2 $3" >&2; exit 1 ;;
esac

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
    "$NAME_IMAGE" make "${targets[@]}"
