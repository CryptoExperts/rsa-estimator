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


def fake_rels_on_block(config, q0, q1):
    args_fake_rels = config.cado_configs.compile_command_fake_rels(
            config.path_forged_poly,
            config.path_renumber_file,
            config.path_forged_relations,
            config.n_threads,
            config.shrink_factor,
            q0,
            q1
        )


    fake_rels(
        pathlib.Path(f"{config.path_fake_relations}_{q0}_{q1}"), append_stdout=False, args_fake_rels=args_fake_rels
    )
    # count the total number of fake relations we got
    with open(f"{config.path_fake_relations}_{q0}_{q1}") as f:
        nrels = sum(1 for line in f if not line.startswith("#"))

    return nrels


def build_fake_rels(config):
    config_las = config.cado_configs.config_las

    if not config.path_renumber_file.exists():
        args_freerel = config_las.compile_command_freerel(
            config.path_forged_poly, config.path_renumber_file, config.n_threads
        )
        freerel(args_freerel)

    LOGGER.info(f"Renumber table stored in {config.path_renumber_file}")

    q0 = config_las.qmin
    q1 = config_las.qmax

    files_fake_rels = []
    nrels = fake_rels_on_block(config, q0, q1)
    files_fake_rels.append(f"{config.path_fake_relations}_{q0}_{q1}")

    update_manifest(config, "filtering", files=[
        config.path_renumber_file,
        f"{config.path_fake_relations}_{q0}_{q1}"
    ], dict={"nrels":nrels})

    return nrels


def run_purge(
    config,
):
    q0 = config.cado_configs.config_las.qmin
    q1 = config.cado_configs.config_las.qmin

    config_filter = config.cado_configs.config_filter

    args_purge = config_filter.compile_purge_command(
        config.path_purged_file,
        f"{config.path_fake_relations}_{q0}_{q1}",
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

    run_purge(config)
    LOGGER.info("Purge done")
    run_merge(config)
    LOGGER.info("Merge done")
    run_replay(config)
    LOGGER.info("Replay done")
