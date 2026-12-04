# syntax=docker/dockerfile:1
FROM debian:bookworm-slim

#Install uv
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /uvx /usr/local/bin/

# The Grid'5000 launcher uses its host UID/GID, which has no entry or writable
# home directory in this image. Keep uv's runtime cache in the writable /tmp.
ENV UV_CACHE_DIR=/tmp/uv-cache

RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates curl && \
    curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key \
        -o /usr/share/keyrings/apt.llvm.org.asc && \
    echo 'deb [signed-by=/usr/share/keyrings/apt.llvm.org.asc] https://apt.llvm.org/bookworm/ llvm-toolchain-bookworm-22 main' \
        > /etc/apt/sources.list.d/llvm-22.list && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential clang-22 cmake git openssh-client libgmp-dev \
        nano sudo libhwloc-dev less && \
    rm -rf /var/lib/apt/lists/*

ARG USERNAME=estimator
RUN useradd --create-home --user-group "$USERNAME" && \
    printf '%s ALL=(ALL:ALL) NOPASSWD:ALL\n' "$USERNAME" \
        > "/etc/sudoers.d/${USERNAME}" && \
    chmod 0440 "/etc/sudoers.d/${USERNAME}"



USER ${USERNAME}
WORKDIR /home/${USERNAME}/rsa_estimator/

ADD --keep-git-dir=true --chown=${USERNAME} \
    git@github.com:CryptoExperts/rsa-estimator.git#master .


WORKDIR /home/${USERNAME}/rsa_estimator
COPY --chown=${USERNAME}:${USERNAME} .env .
RUN make setup

WORKDIR /home/${USERNAME}/rsa_estimator/cado-nfs
COPY --chown=${USERNAME}:${USERNAME} ./local.sh .

RUN export NO_PYTHON_CHECK=1 && export CADO_NFS_NIX_FILE=/dev/null && \
    make cmake && \
    make -j"$(nproc)" all fake_rels

WORKDIR /home/${USERNAME}/rsa_estimator
