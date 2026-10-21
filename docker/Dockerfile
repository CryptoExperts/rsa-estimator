# syntax=docker/dockerfile:1
FROM debian:bookworm-slim

#Install uv
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /uvx /usr/local/bin/

# The Grid'5000 launcher uses its host UID/GID, which has no entry or writable
# home directory in this image. Keep uv's runtime cache in the writable /tmp.
ENV UV_CACHE_DIR=/tmp/uv-cache

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential cmake git openssh-client libgmp-dev curl nano sudo libhwloc-dev less && \
    rm -rf /var/lib/apt/lists/*

ARG USERNAME=estimator
RUN useradd --create-home --user-group "$USERNAME" && \
    printf '%s ALL=(ALL:ALL) NOPASSWD:ALL\n' "$USERNAME" \
        > "/etc/sudoers.d/${USERNAME}" && \
    chmod 0440 "/etc/sudoers.d/${USERNAME}"



USER ${USERNAME}
WORKDIR /home/${USERNAME}

ADD --keep-git-dir=true --chown=${USERNAME} \
    git@git.cryptoexperts.net:client/inria_kleptomaniac.git#master .


WORKDIR /home/${USERNAME}/rsa_estimator
COPY --chown=${USERNAME}:${USERNAME} .env .
RUN make setup

WORKDIR /home/${USERNAME}/rsa_estimator/cado-nfs
COPY --chown=${USERNAME}:${USERNAME} ./local.sh .

RUN export NO_PYTHON_CHECK=1 && export CADO_NFS_NIX_FILE=/dev/null && \
    make cmake && \
    make -j"$(nproc)" all fake_rels

WORKDIR /home/${USERNAME}/rsa_estimator
