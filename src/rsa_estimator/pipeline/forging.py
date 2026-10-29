import json
import logging
import os
import re
import sys
from math import ceil, gcd, inf, prod

from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_polyselect import load_csv_polyselect
from rsa_estimator.polynomial import import_from_cado_file
from rsa_estimator.polynomial_generation.crt import forge_polynomial

from .config_pipeline import load_config_for_runners
from .manifest import update_manifest
from .rotation_gain import (
    estimate_skewness,
    get_quantile_coeffs,
)

LOGGER = logging.getLogger(__name__)


def forge_one_polynomial(
    degree,
    alpha,
    lognorm,
    skew,
    f_coeffs,
    g_coeffs,
    projective_primes,
    path_forged_poly,
    path_folder_candidates,
    n_paths,
    n_max_candidates_per_path,
    alpha_tolerance,
    bound_p,
    target_murphyE,
    smallest_divisor_resultant=None,
):
    # make sure that the ad has is divisible by the projective primes
    product_projective_primes = prod(projective_primes)

    LOGGER.debug(
        f"Projective primes {projective_primes} require the injection of a factor {product_projective_primes} into head coeff."
    )
    old_head_coeff = f_coeffs[-1]
    f_coeffs[-1] = (
        ceil(f_coeffs[-1] / product_projective_primes) * product_projective_primes
    )
    LOGGER.debug(
        f"Replaced original head coeff {old_head_coeff} by {f_coeffs[-1]} to include the projective primes."
    )

    # make sure that ad and a_{d_minus_one} are coprimes
    while gcd(f_coeffs[degree - 1], f_coeffs[degree]) != 1:
        f_coeffs[degree - 1] += 1
        LOGGER.debug(
            f"Increased c{degree - 1} by 1 to avoid common divisor with c{degree}. Now gcd({f_coeffs[degree - 1]}, {f_coeffs[degree]}) = {gcd(f_coeffs[degree - 1], f_coeffs[degree])}"
        )

    num_candidates = 0
    while num_candidates == 0:
        # forge some polynomials
        num_candidates = forge_polynomial(
            degree,
            alpha,
            lognorm,
            g_coeffs,
            f_coeffs[degree - 2 :],
            skew,
            f_coeffs[: degree - 2],
            str(path_folder_candidates),
            n_paths,
            n_max_candidates_per_path,
            alpha_tolerance,
            bound_p,
            smallest_divisor_resultant,
        )

        LOGGER.info("Forging saved %d path winners", num_candidates)
        if num_candidates == 0:
            LOGGER.warning(
                f"Attempting forging again. Raised alpha_tolerance from {alpha_tolerance} to {alpha_tolerance * 2}"
            )
            alpha_tolerance *= 2
            if alpha_tolerance > 1:
                LOGGER.error("The tolerance was increased too much. Forging failed")
                sys.exit(1)

    find_and_store_best_candidate(
        str(path_folder_candidates), num_candidates, target_murphyE, path_forged_poly
    )
    return num_candidates


def find_and_store_best_candidate(
    path_folder_candidates,
    num_candidates,
    target_murphyE,
    path_forged_poly,
):

    LOGGER.info("Ranking %d saved path winners", num_candidates)
    candidates = {}
    for i in range(num_candidates):
        LOGGER.debug(f"Evaluating the quality of candidate {i}")
        polynomial_file = os.path.join(path_folder_candidates, f"{i}", "forged.poly")
        candidate = import_from_cado_file(polynomial_file)
        candidate.compute_score()
        murphyE = candidate.stats.MurphyE
        candidates[i] = (candidate, murphyE)
    if target_murphyE is not None:
        best_candidate_key = min(
            candidates, key=lambda x: abs(candidates[x][1] - target_murphyE)
        )
    else:
        best_candidate_key = max(candidates, key=lambda x: candidates[x][1])
    best_candidate = candidates[best_candidate_key][0]
    LOGGER.info(
        f"Logged the best candidate in {path_forged_poly}. Its MurphyE is {best_candidate.stats.MurphyE} while the target one is {target_murphyE}."
    )
    best_candidate.export_to_file(
        path_forged_poly,
        header="Forged Polynomial",
    )


def smallest_factor_resultant(polynomial_file):

    def parse_base(term):
        term = term.strip()

        if "^" in term:
            base, _ = term.split("^")
            return abs(int(base))
        else:
            # This is the cofactor. To simplify, we just return positive infinity
            return inf

    with open(polynomial_file, "r") as f:
        text = f.readlines()
    m = re.search(r"resultant:\s*(.*)", "\n".join(text))
    if not m:
        LOGGER.error(f"No resultant has been found in the file {polynomial_file}")
        raise ValueError("No resultant has been found in the file")
    factors = sorted(parse_base(x) for x in m.group(1).split("x"))
    if (
        factors[0] == 1
    ):  # case where resultant is negative and -1 is in the decomposition
        return factors[1]
    else:
        return factors[0]


@logged_step("04_forging", baseline=False)
def runner_forge(num_digits=None, path_workdir_root=None, with_target_MurphyE=None):
    config = load_config_for_runners(
        num_digits,
        path_workdir_root,
    )

    if with_target_MurphyE is None:
        with_target_MurphyE = hasattr(config, "path_cado_polynomial")

    if with_target_MurphyE:
        cado_poly = import_from_cado_file(config.path_cado_polynomial)
        cado_poly.compute_score()
        target_murphyE = cado_poly.stats.MurphyE
        LOGGER.info(f"Reference murphyE is {target_murphyE}")
    else:
        target_murphyE = None
        LOGGER.info(f"Reference murphyE is {target_murphyE}")

    with open(config.path_estimation_alpha, "r") as f:
        estimations = json.load(f)

    try:
        alpha = estimations["estimation_alpha"]
    except KeyError:
        LOGGER.error("Please run alpha_estimation before running forging")
        sys.exit(1)

    with open(config.path_estimation_lognorm, "r") as f:
        estimations = json.load(f)

    try:
        lognorm = estimations["estimation_lognorm"]
    except KeyError:
        LOGGER.error("Please run lognorm_estimation before running forging")
        sys.exit(1)

    degree = config.cado_configs.config_polyselect.degree
    LOGGER.info(f"Starting forging with degree {degree}")

    df = load_csv_polyselect(
        config.path_polyselect_csv, config.cado_configs.config_polyselect.degree
    )
    skew = estimate_skewness(df, degree)

    f_coeffs, _ = get_quantile_coeffs(
        df, degree, 0.05
    )  # this prevent to have zero in ad, but make sure it is small enough to not nmake the leveling algorithm crash
    _, g_coeffs = get_quantile_coeffs(df, degree, 0.25)

    n_candidates = forge_one_polynomial(
        degree,
        alpha,
        lognorm,
        skew,
        f_coeffs,
        g_coeffs,
        config.projective_primes,
        config.path_forged_poly,
        config.path_folder_candidates,
        config.n_paths,
        config.n_max_candidates_per_path,
        config.alpha_tolerance,
        config.bound_p_alpha,
        target_murphyE,
        config.bound_divisors_resultant,
    )

    LOGGER.info("Forging completed with %d path winners", n_candidates)

    forged_poly = import_from_cado_file(config.path_forged_poly)
    forged_poly.compute_score()

    update_manifest(
        config,
        "forging",
        dict={
            "n_candidates": n_candidates,
            "candidate_selection": "highest_murphy_e_per_path",
            "lognorm": forged_poly.stats.lognorm,
            "alpha": forged_poly.stats.alpha,
            "E-score": forged_poly.stats.E,
        },
    )
