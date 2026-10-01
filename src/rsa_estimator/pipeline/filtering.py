import logging
import pathlib
from math import log
import sys


from rsa_estimator.cado.commands import (
    PurgeError,
    fake_rels,
    freerel,
    merge,
    purge,
    replay,
)
from rsa_estimator.parsing.parse_purge import NegativeExcess, parse_excess_purge
from rsa_estimator.pipeline.las import run_las_on_block

from .config_pipeline import load_config_for_runners
from .manifest import update_manifest

from rsa_estimator.logging import logged_step

LOGGER = logging.getLogger(__name__)


def fake_rels_on_block(config, q0, q1, nrels, override_output_file=None):
    # check is the sample file exists
    if not pathlib.Path(f"{config.path_forged_relations}_{q0}_{q1}").exists():
        run_las_on_block(
            config.cado_configs,
            config.path_forged_poly,
            config.path_factor_base,
            config.path_forged_relations,
            q0,
            q1,
            t=config.n_threads,
            n_samples=config.n_special_q,
        )

    args_fake_rels = config.cado_configs.compile_command_fake_rels(
            config.path_forged_poly,
            config.path_renumber_file,
            config.path_forged_relations,
            config.n_threads,
            config.shrink_factor,
            q0,
            q1
        )

    # if override_output_file is None:
    if 1:
        # fake_rels(
        #     pathlib.Path(str(config.path_fake_relations)), append_stdout=(nrels != 0), args_fake_rels=args_fake_rels
        # )
        fake_rels(
            pathlib.Path(f"{str(config.path_fake_relations)}_{q0}_{q1}"), append_stdout=False, args_fake_rels=args_fake_rels
        )
        # count the total number of fake relations we got
        with open(f"{str(config.path_fake_relations)}_{q0}_{q1}") as f:
            nrels = sum(1 for line in f if not line.startswith("#"))
    else:
        fake_rels(
            override_output_file, append_stdout=False, args_fake_rels=args_fake_rels
        )
        # in this casem the function returns the number of relations of THIS SLICE ONLY
        with open(override_output_file) as f:
            nrels = sum(1 for line in f if not line.startswith("#"))

    return nrels





# def estimate_number_slices(yield_first_slice, target):
#     # this formula is purely empirical and should be checked for n > 100 digits
#     return ceil((target / yield_first_slice - 1.5) / 0.5 + 1)


def build_fake_rels(config):
    config_las = config.cado_configs.config_las
    args_freerel = config_las.compile_command_freerel(
        config.path_forged_poly, config.path_renumber_file, config.n_threads
    )

    if not config.path_renumber_file.exists():
        freerel(args_freerel)

    LOGGER.info(f"Renumber table stored in {config.path_renumber_file}")

    # for now: just do fake rels on small
    q0 = config_las.qmin
    q1 = config.bound_large_sq


    # We retrieve an estimation of a target number of relations
    # if hasattr(config_las, "rels_wanted"):
    #     rels_wanted  = config_las.rels_wanted // config.shrink_factor
    #     LOGGER.info(f"`rels_wanted is set to {config_las.rels_wanted} in the cado config. We reduce it to {rels_wanted} because of the shrink factor {config.shrink_factor}.")
    # else:
    #     rels_wanted = ((2 * 2**config_las.lpb0 / log(2**config_las.lpb0)) + (2 * 2**config_las.lpb1 / log(2**config_las.lpb1))) / config.shrink_factor
    #     LOGGER.info(f"`rels_wanted` is not set in the cado config. We approximated by {rels_wanted}")

    files_fake_rels = []
    nrels=0
    nrels += fake_rels_on_block(config, q0, q1, nrels)

    update_manifest(config, "filtering", files=[
        config.path_renumber_file,
        config.path_fake_relations
    ], dict={"nrels":nrels})

    files_fake_rels.append(f"{str(config.path_fake_relations)}_{q0}_{q1}")


    # for now: just do fake rels on large
    q0 = config.bound_large_sq
    q1 = config_las.qmax

    # We retrieve an estimation of a target number of relations
    # if hasattr(config_las, "rels_wanted"):
    #     rels_wanted  = config_las.rels_wanted // config.shrink_factor
    #     LOGGER.info(f"`rels_wanted is set to {config_las.rels_wanted} in the cado config. We reduce it to {rels_wanted} because of the shrink factor {config.shrink_factor}.")
    # else:
    #     rels_wanted = ((2 * 2**config_las.lpb0 / log(2**config_las.lpb0)) + (2 * 2**config_las.lpb1 / log(2**config_las.lpb1))) / config.shrink_factor
    #     LOGGER.info(f"`rels_wanted` is not set in the cado config. We approximated by {rels_wanted}")


    nrels += fake_rels_on_block(config, q0, q1, nrels)

    update_manifest(config, "filtering", files=[
        config.path_renumber_file,
        config.path_fake_relations
    ], dict={"nrels":nrels})
    files_fake_rels.append(f"{str(config.path_fake_relations)}_{q0}_{q1}")


    for filename in files_fake_rels:
        sys.stdout.write(pathlib.Path(filename).read_text())

    return nrels


def run_purge(
    config,
    mode="estimator"
):
    config_filter = config.cado_configs.config_filter

    args_purge = config_filter.compile_purge_command(
        config.path_purged_file,
        config.path_fake_relations,
        config.n_threads,
    )

    try:
        purge(config.path_log_purge, args_purge)
    except PurgeError:
        LOGGER.warning("Purge returned the 2 error code: there is probably something wrong with the excess")

    sizes = parse_excess_purge(config.path_log_purge)
    update_manifest(config, "filtering", [
        config.path_purged_file, config.path_log_purge
    ], dict=sizes)
    if sizes["excess"] < 0:
        LOGGER.error(f"Negative excess({sizes["excess"]}): no way to build a matrix")
        raise NegativeExcess


def run_merge(config):
    args_merge = config.cado_configs.config_filter.compile_merge_command(
        config.path_merged_file,
        config.path_purged_file,
        config.value_skip_merge,
        config.n_threads,
    )

    merge(args_merge)
    update_manifest(config, "filtering", [
        config.path_purged_file
    ])


def run_replay(config):
    args_replay = config.cado_configs.config_filter.compile_replay_command(
        config.path_purged_file,
        config.path_merged_file,
        config.path_matrix_bin,
        config.path_index_file,
    )
    replay(args_replay)
    update_manifest(config, "filtering", [
        config.path_merged_file,
        config.path_matrix_bin,
        config.path_index_file,
    ])


@logged_step("07_filtering", baseline=False)
def runner_filtering(num_digits=None, path_workdir_root=None):
    config = load_config_for_runners(num_digits, path_workdir_root)


    # create the fake relations and filter them to create the matrix
    nrels = build_fake_rels(config)
    LOGGER.info(f"{nrels} fake relations have been created")

    # q0 = config.cado_configs.config_las.qmin

    # excess_is_positive = False
    # while not excess_is_positive:
    #     try:
            # run_purge(config, mode="estimator")
    #     except NegativeExcess:
    #         LOGGER.info("Collecting one more slice of fake rels")
    #         nrels = fake_rels_on_block(config, q0 * counter_slices, q0 * (counter_slices + 1), nrels)
    #         counter_slices += 1
    #     else:
    #         excess_is_positive = True
    run_purge(config, mode="estimator")
    LOGGER.info("Purge done")
    run_merge(config)
    LOGGER.info("Merge done")
    run_replay(config)
    LOGGER.info("Replay done")
