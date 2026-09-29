NAME_IMAGE=rsa-estimator

build:
	docker build  . --no-cache --ssh default -t ${NAME_IMAGE}

connect:
	docker run --rm -it ${NAME_IMAGE} bash

save:
	docker save ${NAME_IMAGE}:latest | gzip > ${NAME_IMAGE}.tar.gz
