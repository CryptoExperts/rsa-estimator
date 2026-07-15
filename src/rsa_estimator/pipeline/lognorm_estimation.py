import logging
import os
import pathlib
import sys
from math import log

from rsa_estimator.evt.gpd import gpd_wrapper
from rsa_estimator.parsing.parse_polyselect import (
    parse_log_polyselect,
    write_csv_polyselect,
)
from rsa_estimator.cado.commands import polyselect
from rsa_estimator.utils import create_random_rsa_modulus
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline

LOGGER = logging.getLogger("__name__")


def reduced_polyselect(config):
    # Recompute the incr to run a "reduced" polyselect
    original_incr, increased_incr = compute_realistic_incr(
        config.cado_configs.config_polyselect, config.n_polyselect_tries
    )
    LOGGER.info(f"Increased the incr from {original_incr} to {increased_incr}")
    config.cado_configs.config_polyselect.__setattr__("incr", increased_incr)

    # Sample a random RSA modulus of the right size
    print(config.num_digits, type(config.num_digits))
    random_modulus = create_random_rsa_modulus(round(config.num_digits * log(10) / log(2)))
    config.cado_configs.config_polyselect.__setattr__("n", random_modulus)
    LOGGER.info(f"Random modulusm sampled for reduced polyselect: {random_modulus}")

    # Reduce the number of special-q considereed for each candidate ad
    if hasattr(config, "polyselect_nq"):
        if config.polyselect_nq < config.cado_configs.config_polyselect.nq:
            LOGGER.info(f"Reduced the nq of Polyselect from {config.cado_configs.config_polyselect.nq} to {config.polyselect_nq}")
            setattr(config.cado_configs.config_polyselect, "nq", config.polyselect_nq)
        else:
            LOGGER.info(f"Did not reduce the nq of Polyselect. Kept {config.cado_configs.config_polyselect.nq} because the specified one in the config file of the estimator is {config.polyselect_nq}")

    # Run the polyselect, parse it and format to CSV
    polyselect(
        config.cado_configs.config_polyselect.compile_cmd(),
        stdout=config.path_polyselect_output,
    )

    LOGGER.info(
        f"Output of the reduced run of Polyselect stored in: {config.path_polyselect_output}"
    )

    degree, records = parse_log_polyselect(config.path_polyselect_output)
    df = write_csv_polyselect(config.path_polyselect_csv, degree, records)
    LOGGER.info(
        f"CSV of the data of the reduced Polyselect stored in: {config.path_polyselect_csv}"
    )
    return df, increased_incr, original_incr




def runner_reduced_polyselect():
    num_digits = int(sys.argv[1])
    try:
        path_workdir_root = os.environ["PATH_WORKDIR_PIPELINE"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_WORKDIR is not set")

    path_workdir_root = pathlib.Path(path_workdir_root)
    path_workdir = path_workdir_root / f"{num_digits}"
    # Load the config
    config = ConfigPipeline.unserialize(path_workdir)
    reduced_polyselect(config)



def estimate_lognorm(df, increased_incr, original_incr):

    # Predict the best lognorms for the actual size specified in the parameters
    lognorms = df["opt_lognorm"]
    predicted_minimal_lognorm = gpd_wrapper(
        lognorms, len(lognorms) * round(increased_incr / original_incr)
    )
    LOGGER.info(f"Prediction lognorm: {predicted_minimal_lognorm}")
    return df, predicted_minimal_lognorm


def compute_realistic_incr(config_polyselect, n_polyselect_tries):
    admax = config_polyselect.admax
    admin = config_polyselect.admin
    incr = config_polyselect.incr
    n_tries = (admax - admin) // incr

    if n_tries < n_polyselect_tries:
        LOGGER.warning(
            f"No modification of the `incr` hardcoded in Cado because user sets {n_polyselect_tries} tries for polyselect, while thoe original of cado is {n_tries}"
        )
        return incr, incr
    else:
        ratio = n_tries // n_polyselect_tries
    return incr, incr * round(ratio)
