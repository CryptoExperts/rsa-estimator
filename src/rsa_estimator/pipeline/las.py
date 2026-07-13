from rsa_estimator.cado.commands import las
import logging

LOGGER = logging.getLogger(__name__)

def run_las(
    configs_holder, path_polynomial, path_factor_base, path_output_las, t, n_samples
):
    LOGGER.info(f"Running Las for polynomial {path_polynomial}. Storing results in {path_output_las}")

    las(
        configs_holder.config_las.compile_command_makefb(
            path_polynomial, path_factor_base
        ),
        configs_holder.config_las.compile_command_las(
            path_polynomial,
            path_factor_base,
            path_output_las,
            t=t,
            n_sample=n_samples,
        ),
    )
