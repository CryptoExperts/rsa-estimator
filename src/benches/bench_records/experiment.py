import pathlib
from rsa_estimator.pipeline.linalg import runner_linalg
from rsa_estimator.pipeline.filtering import runner_filtering
from rsa_estimator.pipeline.las import runner_las_forged_poly
from rsa_estimator.pipeline.forging import runner_forge
from rsa_estimator.pipeline.rotation_gain import runner_alpha_estimation
from rsa_estimator.pipeline.lognorm_estimation import runner_estimation, runner_reduced_polyselect
from rsa_estimator.pipeline.pipeline import setup_pipeline
from rsa_estimator.logging import configure_logging
from baseline.steps import runner_score, runner_las
from baseline.setup import runner_setup_baseline
import logging
import os

configure_logging(console=True, file=pathlib.Path(__file__).parent / "records.log")
LOGGER = logging.getLogger(__name__)


def estimate_record(num_digits):
    assert num_digits in [240, 250, 260]
    path_workdir_root = pathlib.Path(__file__).parent / "data"



    # # Run the scoring on the cado poly
    # runner_setup_baseline(num_digits, path_workdir_root)
    # runner_score(num_digits, path_workdir_root)
    # runner_las(num_digits, path_workdir_root)
    # runner_linalg_baseline(num_digits, path_workdir_root)


    setup_pipeline(num_digits, path_workdir_root_override=path_workdir_root)
    # runner_reduced_polyselect(num_digits, path_workdir_root)
    # runner_estimation(num_digits, path_workdir_root)
    # runner_alpha_estimation(num_digits, path_workdir_root)
    runner_forge(num_digits, path_workdir_root)
    # runner_las_forged_poly(num_digits, path_workdir_root)
    # runner_filtering(num_digits, path_workdir_root)
    # runner_linalg(num_digits, path_workdir_root)


def reproduce_rsa_240():
    estimate_record(240)


def reproduce_rsa_250():
    estimate_record(250)

def reproduce_rsa_260():
    estimate_record(260)
