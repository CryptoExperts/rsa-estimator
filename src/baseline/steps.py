import json
import logging

from rsa_estimator.cado.commands import bwc_pl, makefb, mf_scan2, random_matrix
from rsa_estimator.logging import logged_step
from rsa_estimator.pipeline.config_pipeline import (
    load_config_for_runners as load_config_pipeline,
)
from rsa_estimator.pipeline.filtering import run_merge, run_purge, run_replay
from rsa_estimator.pipeline.las import parse_and_export_results_las, run_las_on_block
from rsa_estimator.pipeline.linalg import update_manifest
from rsa_estimator.pipeline.manifest import Manifest
from rsa_estimator.polynomial import import_from_cado_file

from .config_baseline import load_config_for_runners

LOGGER = logging.getLogger(__name__)


@logged_step("01_baseline_score", baseline=True)
def runner_score(num_digits=None, path_workdir=None):
    """Run the score binary to retrieve the stats about the polynomial"""
    config = load_config_for_runners(num_digits, path_workdir)
    polynomial = import_from_cado_file(config.path_cado_polynomial)
    polynomial.compute_score()
    with open(config.path_manifest_score, "w") as f:
        json.dump(
            {"lognorm": polynomial.stats.lognorm, "alpha": polynomial.stats.alpha}, f
        )
    LOGGER.info("Score stored at %s", config.path_manifest_score)


@logged_step("02_baseline_las", baseline=True)
def runner_las(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)

    # Build the factor basis if it does not exist yet
    if not config.path_factor_base.exists():
        args_makefb = config.cado_configs.config_las.compile_command_makefb(
            config.path_cado_polynomial, config.path_factor_base
        )
        makefb(args_makefb)

    # Preheating
    run_las_on_block(
        config.cado_configs,
        config.path_cado_polynomial,
        config.path_factor_base,
        config.path_relations,
        q0=config.cado_configs.config_las.qmin,
        q1=config.bound_large_sq,  # for now, sieve only the small sq
        t=config.n_threads,
        n_samples=0,
    )

    timings_rusage = run_las_on_block(
        config.cado_configs,
        config.path_cado_polynomial,
        config.path_factor_base,
        config.path_relations,
        q0=config.cado_configs.config_las.qmin,
        q1=config.bound_large_sq,  # for now, sieve only the small sq
        t=config.n_threads,
        n_samples=config.n_special_q,
    )
    update_manifest(config, "las", dict={"timings_rusage": timings_rusage})

    qmin = config.cado_configs.config_las.qmin
    data = parse_and_export_results_las(
        str(config.path_relations) + f"_{qmin}_{config.bound_large_sq}"
    )

    update_manifest(
        config,
        "las",
        files=[
            config.path_factor_base,
            config.path_relations,
        ],
        dict=data,
    )


def compute_nrels(path_manifest):
    manifest = Manifest.load("las", path_manifest)
    return sum(manifest.dict["relations_details"]["relations"])


@logged_step("03_baseline_filtering", baseline=True)
def runner_filtering(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)

    run_purge(config)

    run_merge(config)

    run_replay(config)


def generate_random_matrix(config_baseline, shape, density):
    args = config_baseline.cado_configs.config_linalg.compile_random_matrix_command(
        shape[0], shape[1], density, config_baseline.path_random_matrix
    )
    random_matrix(args)
    # now generate the companiion fils (.cw.bin and .rw.bin)
    args_mfscan = config_baseline.cado_configs.config_linalg.compile_mfscan2_command(
        config_baseline.path_random_matrix
    )
    mf_scan2(args_mfscan)


@logged_step("04_baseline_linalg", baseline=True)
def runner_linalg_baseline(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)

    # retrieve the expected size of the matrix
    config_pipeline = load_config_pipeline(num_digits, path_workdir)
    shape, density = (
        Manifest.load("linalg", config_pipeline.path_manifest_linalg).dict["shape"],
        Manifest.load("linalg", config_pipeline.path_manifest_linalg).dict["density"],
    )
    LOGGER.info(f"Shape read: {shape}")

    # generate a random matrix of the appropriate size
    generate_random_matrix(config, shape, density)
    LOGGER.info(f"Matrix stored at {config.path_random_matrix}")

    # run the bwc.pl script
    args_bwc = config.cado_configs.config_linalg.compile_bwc_pl_command(
        config.grid_thread, config.path_random_matrix, config.path_workdir_linalg
    )
    bwc_pl(args_bwc, stdout=config.path_log_bwc)
