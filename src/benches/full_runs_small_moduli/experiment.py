import json
import logging
import pathlib

from baseline.setup import runner_setup_baseline
from baseline.steps import (
    runner_linalg_baseline,
    runner_las,
    runner_score
)
from rsa_estimator.pipeline.linalg import runner_linalg
from rsa_estimator.pipeline.filtering import runner_filtering
from rsa_estimator.pipeline.las import runner_las_forged_poly
from rsa_estimator.pipeline.forging import runner_forge
from rsa_estimator.pipeline.rotation_gain import runner_alpha_estimation
from rsa_estimator.pipeline.lognorm_estimation import runner_estimation, runner_reduced_polyselect
from rsa_estimator.pipeline.pipeline import setup_pipeline
from rsa_estimator.logging import configure_logging


LOGGER = logging.getLogger(__name__)

def wrapper_runners_steps(num_digits):
    path_workdir_root = pathlib.Path(__file__).parent / "data"

    LOGGER.debug(f"Running for {num_digits}")

    # # Run the scoring on the cado poly
    # runner_setup_baseline(num_digits, path_workdir_root)
    # runner_score(num_digits, path_workdir_root)
    # runner_las(num_digits, path_workdir_root)
    # runner_linalg_baseline(num_digits, path_workdir_root)

    # # Run the estimator on the size
    setup_pipeline(num_digits, path_workdir_root_override=path_workdir_root)
    runner_reduced_polyselect(num_digits, path_workdir_root)
    runner_estimation(num_digits, path_workdir_root)
    runner_alpha_estimation(num_digits, path_workdir_root)
    runner_forge(num_digits, path_workdir_root)
    runner_las_forged_poly(num_digits, path_workdir_root)
    runner_filtering(num_digits, path_workdir_root)
    runner_linalg(num_digits, path_workdir_root)




def collect_all_data():
    configure_logging(file=pathlib.Path(__file__).parent / "small_moduli.log")

    path_manifest = pathlib.Path(__file__).parent / "data" / "sizes.manifest"
    with open(path_manifest, 'r') as f:
        sizes = json.load(f)["sizes"]

    for num_digits in sizes:
        print(f"Running for {num_digits}")
        wrapper_runners_steps(num_digits)
