import json
import logging

from rsa_estimator.cado.commands import bwc_pl, mf_scan2, random_matrix
from rsa_estimator.logging import logged_step
from rsa_estimator.pipeline.filtering import run_filtering
from rsa_estimator.pipeline.las import (
    run_las_duplicate_removal,
    run_las_one_sided,
    run_las_two_sided,
)
from rsa_estimator.pipeline.linalg import read_matrix_properties, update_manifest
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


@logged_step("02_baseline_las_duplicate_removal", baseline=True)
def runner_las_duplicate_removal(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)
    run_las_duplicate_removal(
        config,
        config.path_cado_polynomial,
        config.path_folder_las / "cado_relations_unique.las",
    )


@logged_step("03_baseline_las_two_sided", baseline=True)
def runner_las_two_sided(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)
    run_las_two_sided(config, config.path_cado_polynomial, config.path_relations)


@logged_step("04_baseline_las_one_sided", baseline=True)
def runner_las_one_sided(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)
    run_las_one_sided(config, config.path_cado_polynomial)


def compute_nrels(path_manifest):
    manifest = Manifest.load("las", path_manifest)
    return sum(manifest.dict["relations_details"]["relations"])


@logged_step("05_baseline_filtering", baseline=True)
def runner_filtering(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)
    run_filtering(
        config,
        path_polynomial=config.path_cado_polynomial,
        path_sample=config.path_folder_las / "cado_relations_unique.las",
    )
    (config.path_folder_filtering / "filtering.stamp").touch()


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


@logged_step("06_baseline_linalg", baseline=True)
def runner_linalg_baseline(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)

    # Reconstruct the full matrix size from this baseline's filtered fake relations.
    shape, density = read_matrix_properties(config, export=False)
    LOGGER.info(f"Shape read: {shape}")

    # generate a random matrix of the appropriate size
    generate_random_matrix(config, shape, density)
    LOGGER.info(f"Matrix stored at {config.path_random_matrix}")

    # run the bwc.pl script
    args_bwc = config.cado_configs.config_linalg.compile_bwc_pl_command(
        config.grid_thread, config.path_random_matrix, config.path_workdir_linalg
    )
    timings = bwc_pl(args_bwc, stdout=config.path_log_bwc)
    update_manifest(
        config,
        "linalg",
        files=[config.path_random_matrix, config.path_log_bwc],
        dict={
            "shape": shape,
            "density": density,
            "timings_rusage": timings,
            "source_manifest": str(config.path_manifest_filtering),
        },
    )
