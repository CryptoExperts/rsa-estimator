ENV_FILE ?= .env
UV_RUN := uv run --env-file "$(ENV_FILE)"
N_CANDIDATES ?= 1
CANDIDATE_RANKING ?= reference


ifneq (,$(wildcard $(ENV_FILE)))
    include $(ENV_FILE)
    export
endif

ifndef NUM_DIGITS
PIPELINE_TARGETS := \
	setup_pipeline \
	reduced_polyselect \
	estimation_lognorm \
	estimation_alpha \
	forging \
	las_duplicate_removal \
	las_2_sided \
	las_1_sided \
	las_cado_poly \
	filtering \
	linalg \
	estimations \
	pipeline \
	setup_baseline \
	baseline_score\
	baseline \
	baseline_las_duplicate_removal \
	baseline_las_2_sided \
	baseline_las_1_sided \
	baseline_filtering \
	baseline_report \
	report \
	report_comparison \
	comparison \
	baseline_sizes \
	timings baseline_timings comparison_timings \
	compute_las_timings \
	baseline_linalg\
	clean_all \
	clean_logs \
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
DATA_DIR := $(PATH_WORKDIR)/$(NUM_DIGITS)
DATA_DIR_POLYSELECT := $(DATA_DIR)/01_polyselect
DATA_DIR_ESTIMATIONS := $(DATA_DIR)/02_estimations
DATA_DIR_FORGING := $(DATA_DIR)/03_forging
DATA_DIR_LAS := $(DATA_DIR)/04_las
DATA_DIR_FILTERING := $(DATA_DIR)/05_filtering
DATA_DIR_LINALG := $(DATA_DIR)/06_linalg

DATA_BASELINE_DIR := $(PATH_WORKDIR)/$(NUM_DIGITS)_baseline

# Replace these stamp files with actual output files when possible.
SETUP_PIPELINE_STAMP       := $(DATA_DIR)/config.pickle
REDUCED_POLYSELECT_STAMP   := $(DATA_DIR_POLYSELECT)/polyselect.manifest
ESTIMATION_LOGNORM_STAMP   := $(DATA_DIR_ESTIMATIONS)/estimate_lognorm.json
ESTIMATION_ALPHA_STAMP     := $(DATA_DIR_ESTIMATIONS)/estimate_alpha.json
FORGING_STAMP              := $(DATA_DIR_FORGING)/forging.manifest
LAS_DUPLICATE_REMOVAL_STAMP := $(DATA_DIR_LAS)/las_duplicate_removal.stamp
LAS_TWO_SIDED_STAMP        := $(DATA_DIR_LAS)/las_two_sided.stamp
LAS_ONE_SIDED_STAMP        := $(DATA_DIR_LAS)/las_one_sided.stamp
LAS_CADO_POLY_STAMP        := $(DATA_DIR_LAS)/real_relations.las
FILTERING_STAMP            := $(DATA_DIR_FILTERING)/filtering.manifest
LINALG_STAMP               := $(DATA_DIR_LINALG)/linalg.manifest


SETUP_BASELINE_STAMP := $(DATA_BASELINE_DIR)/config.pickle
BASELINE_SCORE_STAMP := $(DATA_BASELINE_DIR)/score.manifest
BASELINE_LAS_DUPLICATE_REMOVAL_STAMP := $(DATA_BASELINE_DIR)/las/las_duplicate_removal.stamp
BASELINE_LAS_TWO_SIDED_STAMP := $(DATA_BASELINE_DIR)/las/las_two_sided.stamp
BASELINE_LAS_ONE_SIDED_STAMP := $(DATA_BASELINE_DIR)/las/las_one_sided.stamp
BASELINE_FILTERING_STAMP := $(DATA_BASELINE_DIR)/filtering/filtering.stamp
BASELINE_LINALG_STAMP               := $(DATA_BASELINE_DIR)/linalg/linalg.manifest


.PHONY: \
	setup \
	test \
	run_notebooks_server \
	run_notebooks_client \
	estimations \
	pipeline \
	setup_pipeline \
	reduced_polyselect \
	estimation_lognorm \
	estimation_alpha \
	forging \
	las_duplicate_removal \
	las_2_sided \
	las_1_sided \
	las_cado_poly \
	filtering \
	linalg \
	clean_all \
	clean_logs \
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

ifeq ($(N_CANDIDATES),1)
pipeline: $(LINALG_STAMP)
	$(UV_RUN) report $(NUM_DIGITS)
else
pipeline: $(FORGING_STAMP)
	N_CANDIDATES=$(N_CANDIDATES) CANDIDATE_RANKING=$(CANDIDATE_RANKING) $(UV_RUN) pipeline_candidates $(NUM_DIGITS)
endif

baseline_sizes: $(BASELINE_SCORE_STAMP) $(BASELINE_LINALG_STAMP)
	$(UV_RUN) report_baseline $(NUM_DIGITS)

comparison: pipeline baseline_sizes
	$(UV_RUN) report_comparison $(NUM_DIGITS)

# Benchmark only saved experiments; never trigger setup or size estimation.
.PHONY: timings baseline_timings comparison_timings compute_las_timings
compute_las_timings:
	$(UV_RUN) compute_las_timings $(NUM_DIGITS)

timings:
	$(UV_RUN) python -m rsa_estimator.timings $(NUM_DIGITS) --workflow estimation

baseline_timings:
	$(UV_RUN) python -m rsa_estimator.timings $(NUM_DIGITS) --workflow baseline

comparison_timings:
	$(UV_RUN) python -m rsa_estimator.timings $(NUM_DIGITS) --workflow comparison

estimations: las_duplicate_removal las_2_sided las_1_sided linalg
	$(UV_RUN) compute_las_timings $(NUM_DIGITS)

setup_pipeline: $(SETUP_PIPELINE_STAMP)

reduced_polyselect: $(REDUCED_POLYSELECT_STAMP)

estimation_lognorm: $(ESTIMATION_LOGNORM_STAMP)

estimation_alpha: $(ESTIMATION_ALPHA_STAMP)

forging: $(FORGING_STAMP)

las_duplicate_removal: $(LAS_DUPLICATE_REMOVAL_STAMP)

las_2_sided: $(LAS_TWO_SIDED_STAMP)

las_1_sided: $(LAS_ONE_SIDED_STAMP)

las_cado_poly: $(LAS_CADO_POLY_STAMP)

filtering: $(FILTERING_STAMP)

linalg: $(LINALG_STAMP)

setup_baseline: $(SETUP_BASELINE_STAMP)

baseline_score: $(BASELINE_SCORE_STAMP)

baseline: baseline_score baseline_las_duplicate_removal baseline_las_2_sided baseline_las_1_sided baseline_linalg
	$(UV_RUN) compute_las_timings $(NUM_DIGITS) --workflow baseline

baseline_las_duplicate_removal: $(BASELINE_LAS_DUPLICATE_REMOVAL_STAMP)

baseline_las_2_sided: $(BASELINE_LAS_TWO_SIDED_STAMP)

baseline_las_1_sided: $(BASELINE_LAS_ONE_SIDED_STAMP)

baseline_filtering: $(BASELINE_FILTERING_STAMP)

baseline_linalg: $(BASELINE_LINALG_STAMP)


# ----------------------------------------------------------------------
# Actual pipeline dependencies
#
# Add source files and real input files to the prerequisite lists.
# When possible, replace the stamp target with the real generated output.
# ----------------------------------------------------------------------
$(SETUP_PIPELINE_STAMP):$(PATH_CONFIGS)/$(NUM_DIGITS).json5
	mkdir -p $(DATA_DIR)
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


$(LAS_DUPLICATE_REMOVAL_STAMP): \
		$(FORGING_STAMP)
	$(UV_RUN) las_duplicate_removal $(NUM_DIGITS)


$(LAS_TWO_SIDED_STAMP): \
		$(FORGING_STAMP)
	$(UV_RUN) las_2_sided $(NUM_DIGITS)


$(LAS_ONE_SIDED_STAMP): \
		$(FORGING_STAMP)
	$(UV_RUN) las_1_sided $(NUM_DIGITS)


$(LAS_CADO_POLY_STAMP): $(SETUP_PIPELINE_STAMP)
	mkdir -p $(@D)
	$(UV_RUN) las_cado_poly $(NUM_DIGITS)


$(FILTERING_STAMP): \
		$(LAS_DUPLICATE_REMOVAL_STAMP)
	$(UV_RUN) filtering $(NUM_DIGITS)


$(LINALG_STAMP): \
		$(FILTERING_STAMP)
	$(UV_RUN) linalg $(NUM_DIGITS)



# ---------------------------
# Commands for Baseline measurements
# --------------------------

$(SETUP_BASELINE_STAMP):\
	$(PATH_CONFIGS_BASELINE)/$(NUM_DIGITS).json5
	mkdir -p $(@D)
	$(UV_RUN) setup_baseline $(NUM_DIGITS)

$(BASELINE_SCORE_STAMP):\
	$(SETUP_BASELINE_STAMP)
	$(UV_RUN) score_baseline $(NUM_DIGITS)


$(BASELINE_LAS_DUPLICATE_REMOVAL_STAMP): $(SETUP_BASELINE_STAMP)
	$(UV_RUN) las_duplicate_removal_baseline $(NUM_DIGITS)

$(BASELINE_LAS_TWO_SIDED_STAMP): $(SETUP_BASELINE_STAMP)
	$(UV_RUN) las_2_sided_baseline $(NUM_DIGITS)

$(BASELINE_LAS_ONE_SIDED_STAMP): $(SETUP_BASELINE_STAMP)
	$(UV_RUN) las_1_sided_baseline $(NUM_DIGITS)

$(BASELINE_FILTERING_STAMP): $(BASELINE_LAS_DUPLICATE_REMOVAL_STAMP)
	$(UV_RUN) filtering_baseline $(NUM_DIGITS)

$(BASELINE_LINALG_STAMP): $(BASELINE_FILTERING_STAMP)
	$(UV_RUN) linalg_baseline $(NUM_DIGITS)


# ----------------------------------------------------------------------
# Cleaning
# ----------------------------------------------------------------------

clean_all:
	$(UV_RUN) clean-all $(NUM_DIGITS)

clean_logs:
	$(UV_RUN) clean-logs $(NUM_DIGITS)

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


# ----------------------------------------------------------------------
# Records reproduction
# ----------------------------------------------------------------------


.PHONY: full_runs_small_moduli
full_runs_small_moduli:
	./reproducibility_scripts/full_runs_small_moduli.sh $(NUM_DIGITS)


PROSPECTIVE_960_DIR := $(abspath src/benches/prospective/RSA_960)
.PHONY: prospective_960
prospective_960:
	$(MAKE) pipeline NUM_DIGITS=289 PATH_CONFIGS="$(PROSPECTIVE_960_DIR)/configs" PATH_CADO_PARAMETERS="$(PROSPECTIVE_960_DIR)/reference_parameters" CANDIDATE_RANKING=highest

PROSPECTIVE_DIR := $(abspath src/benches/prospective/RSA_1024)
.PHONY: prospective
prospective:
	$(MAKE) pipeline NUM_DIGITS=308 PATH_CONFIGS="$(PROSPECTIVE_DIR)/configs" PATH_CADO_PARAMETERS="$(PROSPECTIVE_DIR)/reference_parameters" CANDIDATE_RANKING=highest


.PHONY: baseline_filtering baseline setup_baseline baseline_score baseline_las_duplicate_removal baseline_las_2_sided baseline_las_1_sided baseline_linalg

.PHONY: report baseline_report report_comparison baseline_sizes comparison
# Report existing results, including incomplete experiments, without computing.
report:
	$(UV_RUN) report $(NUM_DIGITS)

baseline_report:
	$(UV_RUN) report_baseline $(NUM_DIGITS)

report_comparison: report baseline_report
	N_CANDIDATES=$(N_CANDIDATES) $(UV_RUN) report_comparison $(NUM_DIGITS)
