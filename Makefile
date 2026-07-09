

setup:
	uv sync --group dev
	uv run pre-commit install
	uv run nbstripout --install

test:
	uv run pytest


run_notebooks_server:
	uv run --env-file .env jupyter lab --no-browser --port=8081

run_notebooks_client:
	ssh -f -N \
		-o ExitOnForwardFailure=yes \
		-L 8081:localhost:8081 \
		-R 19996:localhost:19996 \
		kraken.cryptoexperts.net


# test-fast:
# 	uv run pytest -m "not integration"

# test-notebooks:
# 	uv run pytest --nbmake notebooks/
