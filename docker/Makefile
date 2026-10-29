NAME_IMAGE=rsa-estimator

build:
	docker build  . --no-cache --ssh default -t ${NAME_IMAGE}

connect:
	docker run --rm -it ${NAME_IMAGE} bash

save:
	docker save ${NAME_IMAGE}:latest | gzip > ${NAME_IMAGE}.tar.gz


USER_KRAKEN=nicolas
URL_KRAKEN=kraken.cryptoexperts.net
WORKDIR_KRAKEN=/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/docker

USER_GRID5K=nbon
URL_ACCESS_GRID5K=access.grid5000.fr
SITE_GRID5K=nancy
WORKDIR_GRID5K=rsa_estimator/

push:
	scp  ${USER_KRAKEN}@${URL_KRAKEN}:${WORKDIR_KRAKEN}/${NAME_IMAGE}.tar.gz /tmp
	scp -J ${USER_GRID5K}@${URL_ACCESS_GRID5K} /tmp/${NAME_IMAGE}.tar.gz ${USER_GRID5K}@${SITE_GRID5K}:${WORKDIR_GRID5K}
	scp -J ${USER_GRID5K}@${URL_ACCESS_GRID5K} run_grid5k.sh ${USER_GRID5K}@${SITE_GRID5K}:${WORKDIR_GRID5K}

mount:
	mkdir -p ../workdir_grid5k
	sshfs -o ssh_command="ssh -J ${USER_GRID5K}@${URL_ACCESS_GRID5K}" -o idmap=user -o transform_symlinks -o no_contain_symlinks ${USER_GRID5K}@${SITE_GRID5K}:${WORKDIR_GRID5K}/workdir/ ../workdir_grid5k/
