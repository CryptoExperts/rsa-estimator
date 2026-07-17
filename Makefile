setup:
	uv sync --group dev
	uv run pre-commit install
	uv run nbstripout --install

test:
	uv run --env-file .env pytest


run_notebooks_server:
	uv run --env-file .env jupyter lab --no-browser --port=8081

run_notebooks_client:
	ssh -f -N \
		-o ExitOnForwardFailure=yes \
		-L 8081:localhost:8081 \
		-R 19996:localhost:19996 \
		kraken.cryptoexperts.net


# Building blocks for the pipeline
setup_pipeline:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env setup $(NUM_DIGITS)

reduced_polyselect:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env reduced_polyselect $(NUM_DIGITS)

estimation_lognorm:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env estimation_lognorm $(NUM_DIGITS)

estimation_alpha:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env estimation_alpha $(NUM_DIGITS)

forging:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env forging $(NUM_DIGITS)

las_forged_poly:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env las_forged_poly $(NUM_DIGITS)

las_cado_poly:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env las_cado _poly $(NUM_DIGITS)

filtering:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env filtering $(NUM_DIGITS)

linalg:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env linalg $(NUM_DIGITS)

clean_all:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env clean-all $(NUM_DIGITS)

clean_polyselect:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env clean-step $(NUM_DIGITS) polyselect

clean_forging:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env clean-step $(NUM_DIGITS) forging

clean_las:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env clean-step $(NUM_DIGITS) las

clean_filtering:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env clean-step $(NUM_DIGITS) filtering

clean_linalg:
	$(if $(NUM_DIGITS),,$(error NUM_DIGITS is not set))
	uv run --env-file .env clean-step $(NUM_DIGITS) linalg


# test-fast:
# 	uv run pytest -m "not integration"

# test-notebooks:
# 	uv run pytest --nbmake notebooks/
