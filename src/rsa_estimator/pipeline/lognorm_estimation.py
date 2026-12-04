import json
import logging
from math import log

from rsa_estimator.cado.commands import polyselect
from rsa_estimator.evt.gpd import gpd_wrapper
from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_polyselect import (
    load_csv_polyselect,
    parse_log_polyselect,
    parse_polyselect_time,
    write_csv_polyselect,
)
from rsa_estimator.pipeline.manifest import Manifest, update_manifest
from rsa_estimator.utils import create_random_rsa_modulus

from .config_pipeline import load_config_for_runners

LOGGER = logging.getLogger(__name__)


def compute_realistic_incr(config_polyselect, n_polyselect_tries, n_threads):
    admax = int(float(config_polyselect.admax))
    admin = int(float(getattr(config_polyselect, "admin", 0)))
    config_polyselect.admax = admax
    config_polyselect.admin = admin
    config_polyselect.P = int(float(config_polyselect.P))

    incr = int(config_polyselect.incr)
    n_tries = max(1, (admax - admin) // incr)

    if n_tries <= n_polyselect_tries:
        LOGGER.warning(
            f"No modification of the `incr` hardcoded in Cado because user sets {n_polyselect_tries} tries for polyselect, while thoe original of cado is {n_tries}"
        )
        return incr, incr
    ratio = max(1, n_tries // n_polyselect_tries)
    return incr, incr * ratio


def scale_incr_linearly(config, n_candidates, original_incr=1):
    target = (
        0.9
        * max(n_candidates, 1)
        / config.min_polynomials_for_fitting
        * config.cado_configs.config_polyselect.incr
    )
    return original_incr * max(1, int(target // original_incr))


def reduced_polyselect(config):
    original_cado_nq = int(config.cado_configs.config_polyselect.nq)

    # Recompute the incr to run a "reduced" polyselect
    original_incr, increased_incr = compute_realistic_incr(
        config.cado_configs.config_polyselect,
        config.n_polyselect_tries,
        config.n_threads,
    )
    LOGGER.info(f"Increased the incr from {original_incr} to {increased_incr}")
    config.cado_configs.config_polyselect.__setattr__("incr", increased_incr)

    # Sample a random RSA modulus of the right size
    if hasattr(config, "modulus_bits"):
        random_modulus = create_random_rsa_modulus(config.modulus_bits, exact_bits=True)
    else:
        random_modulus = create_random_rsa_modulus(
            round(config.num_digits * log(10) / log(2))
        )
    config.cado_configs.config_polyselect.__setattr__("n", random_modulus)
    LOGGER.info(f"Random modulusm sampled for reduced polyselect: {random_modulus}")

    # Modify the number of special-q considereed for each candidate ad
    if hasattr(config, "polyselect_nq"):
        if config.polyselect_nq < config.cado_configs.config_polyselect.nq:
            LOGGER.info(
                f"Reduced the nq of Polyselect from {config.cado_configs.config_polyselect.nq} to {config.polyselect_nq}"
            )
        else:
            LOGGER.info(
                f"Increased the nq of Polyselect from {config.cado_configs.config_polyselect.nq} to {config.polyselect_nq}"
            )
        config.cado_configs.config_polyselect.nq = config.polyselect_nq

    n_polynomials = 0
    counter_tries = 1
    while n_polynomials < config.min_polynomials_for_fitting:
        # Run the polyselect, parse it and format to CSV
        polyselect(
            config.cado_configs.config_polyselect.compile_command_polyselect(
                config.n_threads
            ),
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

        n_polynomials = len(df)
        LOGGER.info(f"{len(df)} polynomials have been collected")
        previous_incr = config.cado_configs.config_polyselect.incr
        if n_polynomials < config.min_polynomials_for_fitting:
            LOGGER.info(
                f"{n_polynomials} polynomials have been collected, which is less than the min required {config.min_polynomials_for_fitting}"
            )
            new_incr = scale_incr_linearly(config, n_polynomials, original_incr)
            if new_incr >= previous_incr:
                new_incr = original_incr * max(1, previous_incr // (2 * original_incr))
                LOGGER.info(
                    f"Decreased incr parameter from {previous_incr} to {new_incr} (50% decrease)."
                )
            else:
                LOGGER.info(
                    f"Decreased incr parameter from {previous_incr} to {new_incr} by a linear extrapolation."
                )
            config.cado_configs.config_polyselect.incr = new_incr
            previous_incr = new_incr
            counter_tries += 1
            LOGGER.warning(
                f"Retrying the reduced polyselect with new incr: {new_incr}. This will be the {counter_tries}-th"
            )

    timings = parse_polyselect_time(config.path_polyselect_output)
    return (
        df,
        config.cado_configs.config_polyselect.incr,
        original_incr,
        config.cado_configs.config_polyselect.nq,
        original_cado_nq,
        timings,
    )


@logged_step("01_reduced_polyselect", baseline=False)
def runner_reduced_polyselect(num_digits=None, path_workdir_root=None):
    config = load_config_for_runners(num_digits, path_workdir_root)

    _, increased_incr, original_incr, increased_nq, original_cado_nq, timings = (
        reduced_polyselect(config)
    )
    update_manifest(config, "polyselect", dict=timings)
    update_manifest(
        config,
        "polyselect",
        dict={
            "original increment": original_incr,
            "increased increment": increased_incr,
            "increased_nq": increased_nq,
            "original_nq": original_cado_nq,
        },
    )


def estimate_lognorm(
    config, df, increased_incr, original_incr, increased_nq, original_cado_nq=None
):
    """increased_nq is the corrected nq used in the reduced polyselect"""
    lognorms = df["opt_lognorm"].astype(float)
    cado_nq = (
        original_cado_nq
        if original_cado_nq is not None
        else config.cado_configs.config_polyselect.nq
    )
    predicted_minimal_lognorm = float(
        gpd_wrapper(
            config,
            lognorms,
            max(
                len(lognorms),
                round(
                    len(lognorms)
                    * increased_incr
                    / original_incr
                    * cado_nq
                    / increased_nq
                ),
            ),
        )
    )
    LOGGER.info(f"Prediction lognorm: {predicted_minimal_lognorm}")
    return df, predicted_minimal_lognorm


@logged_step("02_estimation_lognorm", baseline=False)
def runner_estimation(num_digits=None, path_workdir_root=None):
    config = load_config_for_runners(num_digits, path_workdir_root)
    df = load_csv_polyselect(
        config.path_polyselect_csv, config.cado_configs.config_polyselect.degree
    )
    ps_manifest = Manifest.load("polyselect", config.path_manifest_polyselect).dict
    original_incr = ps_manifest["original increment"]
    increased_incr = ps_manifest["increased increment"]
    increased_nq = ps_manifest["increased_nq"]
    original_cado_nq = ps_manifest.get(
        "original_nq", config.cado_configs.config_polyselect.nq
    )

    _, predicted_minimal_lognorm = estimate_lognorm(
        config, df, increased_incr, original_incr, increased_nq, original_cado_nq
    )

    estimation = {"estimation_lognorm": predicted_minimal_lognorm}
    with open(config.path_estimation_lognorm, "w") as f:
        json.dump(estimation, f)

    update_manifest(config, "estimation", dict=estimation)
