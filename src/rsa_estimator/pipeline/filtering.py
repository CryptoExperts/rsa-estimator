import logging
import pathlib

from rsa_estimator.cado.commands import (
    PurgeError,
    fake_rels,
    merge,
    purge,
    replay,
)
from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_purge import NegativeExcess, parse_excess_purge

from .config_pipeline import load_config_for_runners
from .manifest import update_manifest

LOGGER = logging.getLogger(__name__)


def fake_rels_on_block(config, q0, q1, *, path_polynomial=None, path_sample=None):
    if path_polynomial is None:
        path_polynomial = config.path_forged_poly
    if path_sample is None:
        path_sample = config.path_forged_relations_unique
    args_fake_rels = config.cado_configs.compile_command_fake_rels(
        path_polynomial,
        path_sample,
        config.n_threads,
        config.shrink_factor,
        q0,
        q1,
    )

    fake_rels(
        pathlib.Path(f"{config.path_fake_relations}_{q0}_{q1}"),
        args_fake_rels=args_fake_rels,
    )
    # count the total number of fake relations we got
    with open(f"{config.path_fake_relations}_{q0}_{q1}") as f:
        nrels = sum(1 for line in f if not line.startswith("#"))

    return nrels


def build_fake_rels(config, *, path_polynomial=None, path_sample=None):
    config_las = config.cado_configs.config_las

    q0 = config_las.qmin
    if hasattr(config_las, "qmax"):
        q1 = config_las.qmax
    else:
        q1 = 10 * q0

    nrels = fake_rels_on_block(
        config, q0, q1, path_polynomial=path_polynomial, path_sample=path_sample
    )

    update_manifest(config, "filtering", dict={"nrels": nrels})

    return nrels


def run_purge(
    config,
):
    config_las = config.cado_configs.config_las
    q0 = config_las.qmin
    if hasattr(config_las, "qmax"):
        q1 = config_las.qmax
    else:
        q1 = 10 * q0

    config_filter = config.cado_configs.config_filter

    args_purge = config_filter.compile_purge_command(
        config.path_purged_file,
        f"{config.path_fake_relations}_{q0}_{q1}",
        config.n_threads,
    )

    purge_error = None
    try:
        purge(config.path_log_purge, args_purge)
    except PurgeError as exc:
        purge_error = exc

    try:
        sizes = parse_excess_purge(config.path_log_purge)
    except ValueError as exc:
        if purge_error is not None:
            raise purge_error
        raise PurgeError(exc) from exc
    update_manifest(config, "filtering", dict=sizes)
    if purge_error is not None:
        raise purge_error
    if sizes["excess"] < 0:
        LOGGER.error(f"Negative excess({sizes['excess']}): no way to build a matrix")
        raise NegativeExcess(f"Purge produced negative excess: {sizes['excess']}")


def run_merge(config):
    args_merge = config.cado_configs.config_filter.compile_merge_command(
        config.path_merged_file,
        config.path_purged_file,
        config.value_skip_merge,
        config.n_threads,
    )

    merge(args_merge)
    update_manifest(config, "filtering")


def run_replay(config):
    args_replay = config.cado_configs.config_filter.compile_replay_command(
        config.path_purged_file,
        config.path_merged_file,
        config.path_matrix_bin,
        config.path_index_file,
    )
    replay(args_replay)
    update_manifest(config, "filtering")


@logged_step("08_filtering", baseline=False)
def runner_filtering(
    num_digits=None, path_workdir_root=None, *, candidate_workdir=None
):
    if candidate_workdir is None:
        config = load_config_for_runners(num_digits, path_workdir_root)
    else:
        config = load_config_for_runners(
            num_digits, path_workdir_root, candidate_workdir=candidate_workdir
        )

    run_filtering(config)


def run_filtering(config, *, path_polynomial=None, path_sample=None):
    """Generate sampled fake relations and run purge, merge, and replay."""
    nrels = build_fake_rels(
        config, path_polynomial=path_polynomial, path_sample=path_sample
    )
    LOGGER.info(f"{nrels} fake relations have been created")

    run_purge(config)
    LOGGER.info("Purge done")
    run_merge(config)
    LOGGER.info("Merge done")
    run_replay(config)
    LOGGER.info("Replay done")
