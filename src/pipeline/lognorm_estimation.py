import logging
from math import log

from bin_wrappers import polyselect
from evt.gpd import gpd_wrapper
from experiment import create_random_rsa_modulus
from parsing_logs.parse_polyselect import parse_log_polyselect, write_csv_polyselect

LOGGER_LOGNORM = logging.getLogger("rsa_estimator.pipeline.lognorm_estimator")


def estimate_lognorm(num_digits, configs_holder, n_polyselect_tries):
    # Recompute the incr to run a "reduced" polyselect
    original_incr, increased_incr = compute_realistic_incr(
        configs_holder.config_polyselect, n_polyselect_tries
    )
    LOGGER_LOGNORM.info(f"Increased the incr from {original_incr} to {increased_incr}")
    configs_holder.config_polyselect.__setattr__("incr", increased_incr)

    # Sample a random RSA modulus of the right size
    random_modulus = create_random_rsa_modulus(round(num_digits * log(10) / log(2)))
    configs_holder.config_polyselect.__setattr__("n", random_modulus)
    LOGGER_LOGNORM.info(
        f"Random modulusm sampled for reduced polyselect: {random_modulus}"
    )

    # Run the polyselect, parse it and format to CSV
    output_polyselect = polyselect(
        configs_holder.config_polyselect.compile_cmd(), echo=False
    )

    path_buffer_output_polyselect = "/tmp/truc.polys"
    path_buffer_data_polyselect_csv = "/tmp/polyselect.csv"

    with open(path_buffer_output_polyselect, "w") as f:
        f.write(output_polyselect)
    LOGGER_LOGNORM.info(
        f"Output of the reduced run of Polyselect stored in: {path_buffer_output_polyselect}"
    )

    degree, records = parse_log_polyselect(path_buffer_output_polyselect)
    df = write_csv_polyselect(path_buffer_data_polyselect_csv, degree, records)
    LOGGER_LOGNORM.info(
        f"CSV of the data of the reduced Polyselect stored in: {path_buffer_data_polyselect_csv}"
    )

    # Predict the best lognorms for the actual size specified in the parameters
    lognorms = df["opt_lognorm"]
    predicted_minimal_lognorm = gpd_wrapper(
        lognorms, len(lognorms) * round(increased_incr / original_incr)
    )
    LOGGER_LOGNORM.info(f"Prediction lognorm: {predicted_minimal_lognorm}")
    return df, predicted_minimal_lognorm


def compute_realistic_incr(config_polyselect, n_polyselect_tries):
    admax = config_polyselect.admax
    admin = config_polyselect.admin
    incr = config_polyselect.incr
    n_tries = (admax - admin) // incr

    if n_tries < n_polyselect_tries:
        LOGGER_LOGNORM.warning(
            f"No modification of the `incr` hardcoded in Cado because user sets {n_polyselect_tries} tries for polyselect, while thoe original of cado is {n_tries}"
        )
        return n_tries
    else:
        ratio = n_tries // n_polyselect_tries
    return incr, incr * round(ratio)
