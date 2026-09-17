FROM debian:buster
RUN printf 'deb http://archive.debian.org/debian buster main\ndeb http://archive.debian.org/debian-security buster/updates main\n' > /etc/apt/sources.list \
 && apt-get -o Acquire::Check-Valid-Until=false update \
 && apt-get install -y --no-install-recommends build-essential cmake git libgmp-dev libhwloc-dev zlib1g-dev python3 python3-flask python3-requests perl time procps bc file ca-certificates autoconf automake libtool pkg-config clang patch libomp-dev \
 && rm -rf /var/lib/apt/lists/*
ENV LC_ALL=C

WORKDIR /home/nicolas

RUN git clone https://gitlab.inria.fr/cado-nfs/cado-nfs.git /home/nicolas/cado-nfs \
 && cd /home/nicolas/cado-nfs \
 && git checkout -b rsa240 8a72ccdde \
 && env CFLAGS="-O2 -DNDEBUG" CXXFLAGS="-O2 -DNDEBUG" make -j"$(nproc)" las makefb
