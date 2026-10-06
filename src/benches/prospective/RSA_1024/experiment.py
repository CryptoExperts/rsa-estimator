import logging
import pathlib

from rsa_estimator.logging import configure_logging
from rsa_estimator.pipeline.filtering import runner_filtering
from rsa_estimator.pipeline.las import runner_las_forged_poly
from rsa_estimator.pipeline.pipeline import setup_pipeline

configure_logging(console=True, file=pathlib.Path(__file__).parent / "records.log")
LOGGER = logging.getLogger(__name__)


def estimate_rsa_1024():
    num_digits = 310  # actually it should be 308 but that's all we have
    path_workdir_root = pathlib.Path(__file__).parent / "data"

    setup_pipeline(
        num_digits, path_workdir_root_override=path_workdir_root, load_cado_poly=False
    )
    # runner_reduced_polyselect(num_digits, path_workdir_root)
    # runner_estimation(num_digits, path_workdir_root)
    # runner_alpha_estimation(num_digits, path_workdir_root)
    # runner_forge(num_digits, path_workdir_root, with_target_MurphyE=False)
    runner_las_forged_poly(num_digits, path_workdir_root)
    runner_filtering(num_digits, path_workdir_root)
    # runner_linalg(num_digits, path_workdir_root)
