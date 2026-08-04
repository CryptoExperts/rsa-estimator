import itertools
import logging
import os
from math import floor, gcd, prod, sqrt
from random import sample

import galois

from rsa_estimator.polynomial import PolynomialPair

from .generators_mod_p import gen_candidate_mod_p
from .prime_knapsack import knapsack_primes
from .tree import (
    all_paths,
    all_primes,
    partial_alpha_affine,
    projective_alpha
)
from .resultant import linear_resultant_in_Z, linear_resultant_mod_p
import sys

LOGGER = logging.getLogger(__name__)


# This functions outputs a list of coeffs instead of a Polynomial object. This is because the galois library does not support polynomials in rings, only in fields
def crt_lift_polynomial_dict(poly_dict):
    ps = list(poly_dict.keys())
    bar_p = prod(ps)
    LOGGER.debug(f"Lifting to ZZ_{bar_p}")

    polys = list(poly_dict.values())
    dmax = max(f.degree for f in polys if f != 0)

    coeffs = []
    for i in range(dmax + 1):
        residues = []
        moduli = []
        for p, f in poly_dict.items():
            a = f.coefficients(order="asc")[i] if i <= f.degree else 0
            residues.append(a)
            moduli.append(p)
        c = int(residues[0])
        m = moduli[0]
        for a, p in zip(residues[1:], moduli[1:]):
            c = galois.crt([c, int(a)], [m, p])
            m *= p
        coeffs.append(c)
    LOGGER.debug(f"Coefficients of the lifted polynomial: {coeffs}")
    return coeffs


def generator_is_empty(gen):
    try:
        first = next(gen)
    except StopIteration:
        return True, None
    return False, first


def restart_gen(gen, first):
    yield first
    yield from gen


def gen_candidate_polynomials(q_ps, primes, precomputed_coeffs, degree):
    gens = [
        (p, gen_candidate_mod_p(q_p, p, precomputed_coeffs, degree, with_checks=True))
        for q_p, p in zip(q_ps, primes)
    ]

    def rec(i, state):
        if i == len(gens):
            LOGGER.debug("Lifting a polynomial")
            yield crt_lift_polynomial_dict(state)
            return

        p, gen = gens[i]
        for f in gen:
            state[p] = f
            yield from rec(i + 1, state)
            del state[p]

    yield from rec(0, {})


def compute_primes_projective(ad, ad_minus_one, check_coprimality=True):
    """
    For RSA Estimator, it is handy to check that gcd(ad, ad_minus_one) == 1 to avoid multiple projective roots. But this test can be turned off  with `check_coprimality`
    """
    result = []
    for p in all_primes(round(sqrt(abs(ad)))):
        if ad % p == 0:
            if check_coprimality:
                assert ad_minus_one % p != 0, (
                    f"Prime {p} divided a_d, but also a_[d-1]. This is a problem, because the projective root will not behave like a simple root."
                )
            result.append(p)
    return result




def level_coeffs_low_degree(
    low_degree_coeffs,
    high_degree_coeffs,
    target_lognorm,
    skew,
    bar_p,
):
    """Add multiples of bar_p until reaching the target lognorm."""

    def quick_lognorm(coeffs, skew):
        return PolynomialPair(
            1,
            coeffs + high_degree_coeffs,
            [1, 1],
            skew,
        ).compute_lognorm()

    original_coeffs = low_degree_coeffs.copy()
    lognorm = quick_lognorm(original_coeffs, skew)

    LOGGER.debug(
        "Original lognorm was %s. Target is %s. Skewness is %s. bar_p = %s",
        lognorm,
        target_lognorm,
        skew,
        bar_p
    )

    # If necessary, we reduce skewness until getting a lognorm small enough
    original_skew = skew
    while lognorm < target_lognorm:
        skew /= 2
        lognorm = quick_lognorm(original_coeffs, skew)
        if skew < 2:
            LOGGER.critical("Skew has been reduced to 1. Halting.")
            sys.exit(1)

    if original_skew != skew:
        LOGGER.debug(
            "Original skew was %s and has been reduced to %s",
            original_skew, skew
        )

    n_coeffs = len(original_coeffs)

    def coeffs_after(n_steps):
        full_rounds, remainder = divmod(n_steps, n_coeffs)

        return [
            coeff + (full_rounds + (i < remainder)) * bar_p
            for i, coeff in enumerate(original_coeffs)
        ]

    def lognorm_after(n_steps, skew):
        return quick_lognorm(coeffs_after(n_steps), skew)

    # Exponentially search for an upper bound.
    lower = 0
    upper = 1

    while lognorm_after(upper, skew) < target_lognorm:
        lower = upper
        upper *= 2

    # Find the first number of additions reaching the target.
    while lower + 1 < upper:
        middle = (lower + upper) // 2

        if lognorm_after(middle, skew) < target_lognorm:
            lower = middle
        else:
            upper = middle

    low_degree_coeffs[:] = coeffs_after(upper)
    lognorm = quick_lognorm(low_degree_coeffs, skew)

    LOGGER.debug(
        "Reached lognorm %s after %s additions. Target was %s",
        lognorm,
        upper,
        target_lognorm,
    )

    for signs in itertools.product([-1, 1], repeat=len(low_degree_coeffs)):
        leveled = [
            sign * coeff
            for sign, coeff in zip(signs, low_degree_coeffs)
        ]
        lognorm = quick_lognorm(leveled, skew)

        LOGGER.debug(
            "With signs %s, the lognorm is %s. Target is %s",
            signs,
            lognorm,
            target_lognorm,
        )
        yield signs, leveled, skew


def roots_mod_p(coeffs, p):
    poly_p = galois.Poly([c % p for c in coeffs], field=galois.GF(p))
    return len(poly_p.roots())


def format_output(
    polynomial,
    target_alpha,
    alpha_beyond,
    signs,
    resultant,
    bound_factorization=100000,
):
    LOGGER.debug("Starting to factor the resultant")
    primes_factors, exponents, cofactor = galois.trial_division(
        abs(resultant), B=bound_factorization
    )
    LOGGER.debug("Factorization done")
    assert len(primes_factors) == len(exponents)
    resultant_factorization = " x ".join([f"{pi}^{ei}" for pi, ei in zip(primes_factors, exponents)])
    if len(primes_factors) > 0:
        resultant_factorization += " x "
    resultant_factorization += f"fact({cofactor})"

    if resultant < 0:
        resultant_factorization = "-1 x " + resultant_factorization

    return f"""# Crafted polynomial:
{polynomial.to_string()}
# target_alpha: {target_alpha}
# alpha_beyond: {alpha_beyond}
# signs: {signs},
# resultant: {resultant_factorization}"""


def compute_alpha_beyond_bound(f_coeffs, primes_set, bound_p):
    # compute_alpha between bound_p and 2000
    alpha_beyond = 0
    for p in all_primes(bound_p):
        if p not in primes_set:
            q_p = roots_mod_p(f_coeffs, p)
            alpha_beyond += partial_alpha_affine(p, q_p)
    return alpha_beyond



# TODO: clean that
def generate_linear_polynomial(f_coeffs, original_g_coeffs, bound_p, smallest_divisor_resultant=None):
    """sample the two coefficients of a linear polynomial of the right sizes, and such that Res(f, g) has no small prime factor"""
    primes, bar_p = knapsack_primes(
        min(abs(original_g_coeffs[0]), abs(original_g_coeffs[1])),
        bound_p
    )
    LOGGER.info(f"Resultant won't be divisible by: {primes}")

    g_mod_ps = {}
    for p in primes:
        found_mod_p = False
        values = sample(range(p), k=p)
        for a, b in itertools.product(values, repeat=2):
            if a % p == 0:
                continue
            if linear_resultant_mod_p(f_coeffs, b, a, p) != 0:
                Fp = galois.GF(p)
                g_mod_ps[p] = galois.Poly([b, a], field=Fp, order='asc')
                found_mod_p = True
                break
        if not found_mod_p:
            LOGGER.info(f"Impossible to find a linear polynomial with nonzero resultant mod {p}")
            raise ValueError
    coeffs_poly_lifted = crt_lift_polynomial_dict(g_mod_ps)
    LOGGER.info(f"Coefficients of the linear polynomial lifted: {coeffs_poly_lifted}")
    # level the degree-zero coefficient byy multiple of \bar P
    old_degree_0_coeff = original_g_coeffs[0]
    current_degree_0_coeff = int(coeffs_poly_lifted[0])
    k = floor((old_degree_0_coeff - current_degree_0_coeff) / bar_p)
    current_degree_0_coeff += k * bar_p
    # the degree-one coefficient has already the right size
    return [current_degree_0_coeff, coeffs_poly_lifted[1]]


def gen_candidate_polynomials_main(
    degree,
    target_alpha,
    target_lognorm,
    g_coeffs,
    precomputed_coeffs,
    skew,
    original_low_degree_coeffs,
    n_paths,
    alpha_tolerance,
    bound_p,
    smallest_divisor_resultant=None
):
    ad = precomputed_coeffs[-1]

    original_g_coeffs = g_coeffs

    original_a_d_minus_3 = original_low_degree_coeffs[-1]


    computed_proj_alpha = projective_alpha(ad)
    LOGGER.debug(
        f"Projective alpha induced by projective primes is {computed_proj_alpha}"
    )

    projective_primes =  galois.factors(ad)[0]

    primes_set, bar_p = knapsack_primes(abs(original_a_d_minus_3), bound_p)
    LOGGER.debug(f"bar_p = {bar_p} (product of {primes_set})")

    paths = all_paths(
        target_alpha, primes_set, degree, projective_primes, alpha_tolerance
    )

    counter_path = 0
    for q_ps, alpha_attained in paths:
        path_has_produced = False
        if counter_path >= n_paths:
            return
        LOGGER.debug(
            f"""One valid path found with roots: {[f"{p}:{qp}" for qp, p in zip(q_ps, primes_set)]}; alpha_attained: {alpha_attained}"""
        )
        assert len(q_ps) == len(primes_set), f"{q_ps} vs {primes_set}"

        # run the main solving loop. It produces a generator of candidates that match the requirements
        LOGGER.debug("Beginning to generate polynomials with this path")
        candidates = gen_candidate_polynomials(
            q_ps, primes_set, precomputed_coeffs, degree
        )

        for candidate in candidates:
            LOGGER.debug(f"Trying the candidate : {candidate}")
            for signs, coeffs_low_degrees, updated_skew in level_coeffs_low_degree(
                candidate[:degree + 1 - len(precomputed_coeffs)],
                candidate[degree + 1 - len(precomputed_coeffs):],
                target_lognorm,
                skew,
                bar_p,
            ):
                f_coeffs = [int(c) for c in coeffs_low_degrees] + [
                    c for c in precomputed_coeffs
                ]
                LOGGER.debug("Computing alpha_beyond")

                alpha_beyond = compute_alpha_beyond_bound(f_coeffs, primes_set, bound_p)
                if abs(alpha_beyond) > alpha_tolerance:
                    LOGGER.info(
                        f"One candidate rejected because alpha beyond too large: abs({alpha_beyond}) > alpha_tolerance"
                    )
                    continue
                if gcd(*f_coeffs) == 1:
                    LOGGER.info("The GCD of the coefficients of f is 1. Moving to linear polynomial generation")
                    try:
                        g_coeffs = generate_linear_polynomial(
                            f_coeffs,
                            original_g_coeffs,
                            bound_p,
                            smallest_divisor_resultant
                        )
                    except ValueError:
                        LOGGER.debug("Linear polynomial generation failed. Moving to the next candidate")
                        continue
                    LOGGER.info("Linear Polynomial generated")
                    resultant = linear_resultant_in_Z(
                        f_coeffs, g_coeffs[0], g_coeffs[1]
                    )
                    LOGGER.info(f"One candidate found. For q_ps = {q_ps}")
                    candidate = PolynomialPair(
                        abs(int(resultant)), f_coeffs, g_coeffs, updated_skew
                    )  # I put an abs beccause cado cannot parse negative values for n

                    path_has_produced = True
                    yield {
                        "polynomial": candidate,
                        "target_alpha": target_alpha,
                        "alpha_beyond": alpha_beyond,
                        "signs": signs,
                        "resultant": resultant,
                    }
                else:
                    LOGGER.info("The GCD of the coefficients of f is not 1. Trying the next candidate")
            if path_has_produced:
                LOGGER.info("Counter path incermented")
                counter_path += 1
                break


def forge_polynomial(
    degree,
    target_alpha,
    target_lognorm,
    g_coeffs,
    precomputed_coeffs,
    skew,
    original_low_degree_coeffs,
    folder_candidates,
    n_paths,
    alpha_tolerance,
    bound_p,
    smallest_divisor_resultant
):
    LOGGER.info(f"Creating the folder {folder_candidates} to store the candidates")
    os.makedirs(folder_candidates, exist_ok=True)
    counter = 0
    for i, candidate in enumerate(
        gen_candidate_polynomials_main(
            degree,
            target_alpha,
            target_lognorm,
            g_coeffs,
            precomputed_coeffs,
            skew,
            original_low_degree_coeffs,
            n_paths,
            alpha_tolerance,
            bound_p,
            smallest_divisor_resultant
        )
    ):
        current_folder = os.path.join(folder_candidates, f"{i}")
        os.makedirs(current_folder, exist_ok=True)

        outfile = os.path.join(current_folder, "forged.poly")
        content = format_output(**candidate)

        LOGGER.info(
            f"Candidate {i} has been stored in {outfile}! TODO: Add more infos about the candidate in this log message."
        )
        with open(outfile, "w") as f:
            f.write(content)
        counter += 1
    return counter
