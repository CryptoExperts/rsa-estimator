ifneq ("$(wildcard .env)","")
include .env
export
endif


UV_RUN := uv run --env-file .env

ifndef NUM_DIGITS
PIPELINE_TARGETS := \
	setup_pipeline \
	reduced_polyselect \
	estimation_lognorm \
	estimation_alpha \
	forging \
	las_forged_poly \
	las_cado_poly \
	filtering \
	linalg \
	pipeline \
	clean_all \
	clean_polyselect \
	clean_forging \
	clean_las \
	clean_filtering \
	clean_linalg

ifneq ($(filter $(PIPELINE_TARGETS),$(MAKECMDGOALS)),)
$(error NUM_DIGITS is not set. Usage: make <target> NUM_DIGITS=155)
endif
endif

 # read from the .env file
DATA_DIR := $(PATH_WORKDIR_PIPELINE)/$(NUM_DIGITS)
DATA_DIR_POLYSELECT := $(DATA_DIR)/polyselect
DATA_DIR_ESTIMATIONS := $(DATA_DIR)/estimations
DATA_DIR_LAS := $(DATA_DIR)/las

# Replace these stamp files with actual output files when possible.
SETUP_PIPELINE_STAMP       := $(DATA_DIR)/config.pickle
REDUCED_POLYSELECT_STAMP   := $(DATA_DIR_POLYSELECT)/polyselect.manifest
ESTIMATION_LOGNORM_STAMP   := $(DATA_DIR_ESTIMATIONS)/estimate_lognorm.json
ESTIMATION_ALPHA_STAMP     := $(DATA_DIR_ESTIMATIONS)/estimate_alpha.json
FORGING_STAMP              := $(DATA_DIR)/forging.manifest
LAS_FORGED_POLY_STAMP      := $(DATA_DIR_LAS)/forged_relations.las
LAS_CADO_POLY_STAMP        := $(DATA_DIR_LAS)/real_relations.las
FILTERING_STAMP            := $(DATA_DIR)/filtering/filtering.manifest
LINALG_STAMP               := $(DATA_DIR)/linalg/linalg.manifest

.PHONY: \
	setup \
	test \
	run_notebooks_server \
	run_notebooks_client \
	pipeline \
	setup_pipeline \
	reduced_polyselect \
	estimation_lognorm \
	estimation_alpha \
	forging \
	las_forged_poly \
	las_cado_poly \
	filtering \
	linalg \
	clean_all \
	clean_polyselect \
	clean_forging \
	clean_las \
	clean_filtering \
	clean_linalg


setup:
	uv sync --group dev
	uv run pre-commit install
	uv run nbstripout --install


test:
	$(UV_RUN) pytest


run_notebooks_server:
	$(UV_RUN) jupyter lab --no-browser --port=8081


run_notebooks_client:
	ssh -f -N \
		-o ExitOnForwardFailure=yes \
		-L 8081:localhost:8081 \
		-R 19996:localhost:19996 \
		kraken.cryptoexperts.net


# ----------------------------------------------------------------------
# User-facing pipeline targets
# ----------------------------------------------------------------------

pipeline: linalg

setup_pipeline: $(SETUP_PIPELINE_STAMP)

reduced_polyselect: $(REDUCED_POLYSELECT_STAMP)

estimation_lognorm: $(ESTIMATION_LOGNORM_STAMP)

estimation_alpha: $(ESTIMATION_ALPHA_STAMP)

forging: $(FORGING_STAMP)

las_forged_poly: $(LAS_FORGED_POLY_STAMP)

las_cado_poly: $(LAS_CADO_POLY_STAMP)

filtering: $(FILTERING_STAMP)

linalg: $(LINALG_STAMP)


# ----------------------------------------------------------------------
# Actual pipeline dependencies
#
# Add source files and real input files to the prerequisite lists.
# When possible, replace the stamp target with the real generated output.
# ----------------------------------------------------------------------
$(SETUP_PIPELINE_STAMP):$(PATH_CONFIG_PIPELINE)
	mkdir -p $(@D)
	$(UV_RUN) setup $(NUM_DIGITS)

$(REDUCED_POLYSELECT_STAMP): \
		$(SETUP_PIPELINE_STAMP)
	$(UV_RUN) reduced_polyselect $(NUM_DIGITS)


$(ESTIMATION_LOGNORM_STAMP): \
		$(REDUCED_POLYSELECT_STAMP)
	$(UV_RUN) estimation_lognorm $(NUM_DIGITS)


$(ESTIMATION_ALPHA_STAMP): \
		$(REDUCED_POLYSELECT_STAMP) \
		$(ESTIMATION_LOGNORM_STAMP)
	$(UV_RUN) estimation_alpha $(NUM_DIGITS)


$(FORGING_STAMP): \
		$(ESTIMATION_LOGNORM_STAMP) \
		$(ESTIMATION_ALPHA_STAMP)
	$(UV_RUN) forging $(NUM_DIGITS)


$(LAS_FORGED_POLY_STAMP): \
		$(FORGING_STAMP)
	$(UV_RUN) las_forged_poly $(NUM_DIGITS)


$(LAS_CADO_POLY_STAMP): $(SETUP_PIPELINE_STAMP)
	mkdir -p $(@D)
	$(UV_RUN) las_cado_poly $(NUM_DIGITS)


$(FILTERING_STAMP): \
		$(LAS_FORGED_POLY_STAMP)
	$(UV_RUN) filtering $(NUM_DIGITS)


$(LINALG_STAMP): \
		$(FILTERING_STAMP)
	$(UV_RUN) linalg $(NUM_DIGITS)


# ----------------------------------------------------------------------
# Cleaning
# ----------------------------------------------------------------------

clean_all:
	$(UV_RUN) clean-all $(NUM_DIGITS)

clean_polyselect:
	$(UV_RUN) clean-step $(NUM_DIGITS) polyselect

clean_forging:
	$(UV_RUN) clean-step $(NUM_DIGITS) forging

clean_las:
	$(UV_RUN) clean-step $(NUM_DIGITS) las

clean_filtering:
	$(UV_RUN) clean-step $(NUM_DIGITS) filtering
	rm $(FILTERING_STAMP)

clean_linalg:
	$(UV_RUN) clean-step $(NUM_DIGITS) linalg
	rm $(LINALG_STAMP)




# # test-fast:
# # 	uv run pytest -m "not integration"

# # test-notebooks:
# # 	uv run pytest --nbmake notebooks/
