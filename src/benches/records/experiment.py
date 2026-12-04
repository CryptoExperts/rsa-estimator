import logging
import pathlib

from rsa_estimator.logging import configure_logging
from rsa_estimator.pipeline.forging import runner_forge
from rsa_estimator.pipeline.pipeline import setup_pipeline

configure_logging(console=True, file=pathlib.Path(__file__).parent / "records.log")
LOGGER = logging.getLogger(__name__)


def estimate_record(num_digits):
    assert num_digits in [240, 250, 260, 270]
    path_workdir_root = pathlib.Path(__file__).parent / "data"

    # # Run the scoring on the cado poly
    # runner_setup_baseline(num_digits, path_workdir_root)
    # runner_score(num_digits, path_workdir_root)
    # runner_las_two_sided(num_digits, path_workdir_root)
    # runner_linalg_baseline(num_digits, path_workdir_root)

    setup_pipeline(num_digits, path_workdir_root_override=path_workdir_root)
    # runner_reduced_polyselect(num_digits, path_workdir_root)
    # runner_estimation(num_digits, path_workdir_root)
    # runner_alpha_estimation(num_digits, path_workdir_root)
    runner_forge(num_digits, path_workdir_root)
    # runner_las_two_sided(num_digits, path_workdir_root)
    # runner_filtering(num_digits, path_workdir_root)
    # runner_linalg(num_digits, path_workdir_root)


def reproduce_rsa_240():
    estimate_record(240)


def reproduce_rsa_250():
    estimate_record(250)


def reproduce_rsa_260():
    estimate_record(260)


def reproduce_rsa_270():
    estimate_record(270)
