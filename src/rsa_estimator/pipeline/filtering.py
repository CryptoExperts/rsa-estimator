import logging
import pathlib

from .manifest import update_manifest
from .config_pipeline import load_config_for_runners

from rsa_estimator.cado.commands import fake_rels, freerel, merge, purge, replay

LOGGER = logging.getLogger("__name__")


def build_fake_rels(config):
    args_freerel = config.cado_configs.config_las.compile_command_freerel(
        config.path_forged_poly, config.path_renumber_file, config.n_threads
    )

    freerel(args_freerel)

    LOGGER.info(f"Renumber table stored in {config.path_renumber_file}")

    args_fake_rels = config.cado_configs.compile_command_fake_rels(
            config.path_forged_poly,
            config.path_renumber_file,
            config.path_forged_relations,
            config.n_threads,
            config.shrink_factor,
        )

    fake_rels(
        pathlib.Path(str(config.path_fake_relations)), args_fake_rels
    )

    # count the total number of fake relations we got
    with open(config.path_fake_relations) as f:
        nrels = sum(1 for line in f if not line.startswith("#"))

    update_manifest(config, "filtering", files=[
        config.path_renumber_file,
        config.path_fake_relations
    ], dict={"nrels":nrels})

    return nrels


def run_purge(
    config,
    nrels,
):
    config_filter = config.cado_configs.config_filter
    nprimes = int(config_filter.compute_nprimes(config.shrink_factor))
    # col-min-index (cmi)
    cmi = nprimes // 2
    # col-max-index = nprimes
    args_purge = config_filter.compile_purge_command(
        config.path_purged_file,
        config.path_fake_relations,
        nrels,
        cmi,
        nprimes,
        config.n_threads,
    )

    purge(config.path_log_purge, args_purge)

    with open(config.path_log_purge) as f:
        if any("number of rows < number of columns + keep" in line for line in f):
            LOGGER.critical("Negative excess: no way to build a matrix")

    update_manifest(config, "filtering", [
        config.path_purged_file, config.path_log_purge
    ])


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


def runner():
    config = load_config_for_runners()
    assert config.path_forged_relations.exists(), "Please run LAS before running filtering"
    # create the fake relations and filter them to create the matrix
    nrels = build_fake_rels(config)
    LOGGER.info(f"{nrels} fake relations have been created")
    run_purge(config, nrels)
    LOGGER.info("Purge done")
    run_merge(config)
    LOGGER.info("Merge done")
    run_replay(config)
    LOGGER.info("Replay done")
