import hashlib
import itertools
import json
import logging
import os
import random
from math import gcd, isfinite, prod, sqrt

import galois

from rsa_estimator.polynomial import PolynomialPair

from .generators_mod_p import gen_candidate_mod_p
from .prime_knapsack import knapsack_primes
from .resultant import linear_resultant_in_Z, linear_resultant_mod_p
from .tree import all_paths, all_primes, partial_alpha_affine, projective_alpha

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
        if c > bar_p // 2:
            c -= bar_p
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
    """Find c_i' = c_i + sign_i * k_i * bar_p near target_lognorm."""

    def quick_lognorm(coeffs, skew):
        return PolynomialPair(
            1,
            coeffs + high_degree_coeffs,
            [1, 1],
            skew,
        ).compute_lognorm()

    original_coeffs = low_degree_coeffs.copy()

    # Reduce skew until the starting polynomial is below target.
    lognorm = quick_lognorm(original_coeffs, skew)
    if lognorm > target_lognorm:
        skew = PolynomialPair(
            1, original_coeffs + high_degree_coeffs, [1, 1], skew
        ).recompute_best_skewness()
        lognorm = quick_lognorm(original_coeffs, skew)

    while lognorm > target_lognorm:
        skew /= 2

        if skew < 2:
            LOGGER.debug(
                "Skew has been reduced below 2. Moving on to the next candidate."
            )
            return

        lognorm = quick_lognorm(original_coeffs, skew)

    n_coeffs = len(original_coeffs)

    for signs in itertools.product([-1, 1], repeat=n_coeffs):
        coeffs = original_coeffs.copy()
        ks = [0] * n_coeffs

        def error(coeffs):
            return abs(quick_lognorm(coeffs, skew) - target_lognorm)

        improved = True

        while improved:
            improved = False

            for i, sign in enumerate(signs):
                current_k = ks[i]
                current_error = error(coeffs)

                def candidate_for(k):
                    candidate = coeffs.copy()
                    candidate[i] = original_coeffs[i] + sign * k * bar_p
                    return candidate

                def lognorm_for(k):
                    return quick_lognorm(candidate_for(k), skew)

                # Search forward from the current k_i.
                lower = current_k
                upper = max(current_k + 1, 1)

                # Exponentially find where we cross the target.
                while lognorm_for(upper) < target_lognorm:
                    lower = upper
                    upper = max(upper + 1, 2 * upper)

                # Binary search the crossing.
                while lower + 1 < upper:
                    middle = (lower + upper) // 2

                    if lognorm_for(middle) < target_lognorm:
                        lower = middle
                    else:
                        upper = middle

                # Check both sides of the crossing, plus the current k.
                best_k = min(
                    {current_k, lower, upper},
                    key=lambda k: abs(lognorm_for(k) - target_lognorm),
                )

                best_coeffs = candidate_for(best_k)
                best_error = error(best_coeffs)

                if best_error < current_error:
                    ks[i] = best_k
                    coeffs = best_coeffs
                    improved = True

        skew_out = PolynomialPair(
            1, coeffs + high_degree_coeffs, [1, 1], skew
        ).recompute_best_skewness()
        lognorm = quick_lognorm(coeffs, skew_out)

        LOGGER.debug(
            "Signs %s, ks %s: lognorm=%s, target=%s",
            signs,
            ks,
            lognorm,
            target_lognorm,
        )

        yield signs, coeffs, skew_out


def roots_mod_p(coeffs, p):
    poly_p = galois.Poly([c % p for c in coeffs], field=galois.GF(p), order="asc")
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
    resultant_factorization = " x ".join(
        [f"{pi}^{ei}" for pi, ei in zip(primes_factors, exponents)]
    )
    if len(primes_factors) > 0:
        resultant_factorization += " x "
    resultant_factorization += f"fact({cofactor})"

    if resultant < 0:
        resultant_factorization = "-1 x " + resultant_factorization

    if polynomial.stats is None:
        polynomial.compute_score()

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


def generate_linear_polynomial(f_coeffs, original_g_coeffs, bound_p):
    """sample the two coefficients of a linear polynomial of the right sizes, and such that Res(f, g) has no small prime factor"""
    # In practice the smallest in abs is always the degree one coeff. And we level the degree zero
    primes, bar_p = knapsack_primes(abs(original_g_coeffs[1]), bound_p)
    LOGGER.debug(f"Resultant won't be divisible by: {primes}")

    seed = int.from_bytes(
        hashlib.sha256(
            f"{[int(c) for c in f_coeffs]}:{[int(c) for c in original_g_coeffs]}:{int(bound_p)}".encode()
        ).digest(),
        "big",
    )
    rng = random.Random(seed)
    g_mod_ps = {}
    for p in primes:
        found_mod_p = False
        values = rng.sample(range(p), k=p)
        for a, b in itertools.product(values, repeat=2):
            if a % p == 0:
                continue
            if linear_resultant_mod_p(f_coeffs, b, a, p) != 0:
                Fp = galois.GF(p)
                g_mod_ps[p] = galois.Poly([b, a], field=Fp, order="asc")
                found_mod_p = True
                break
        if not found_mod_p:
            LOGGER.debug(
                f"Impossible to find a linear polynomial with nonzero resultant mod {p}"
            )
            raise ValueError
    coeffs_poly_lifted = crt_lift_polynomial_dict(g_mod_ps)
    LOGGER.debug(
        f"Coefficients of the linear polynomial lifted: {coeffs_poly_lifted} in Z_{bar_p}"
    )
    # For each sign combination, level the coefficients by multiple of \bar P
    for signs in itertools.product([-1, 1], repeat=2):
        lifted = []
        for sign, old, curr in zip(signs, original_g_coeffs, coeffs_poly_lifted):
            old_flipped = sign * old
            k = round((old_flipped - curr) / bar_p)
            lifted.append(int(curr) + k * bar_p)
        while lifted[0] == 0 or gcd(abs(lifted[0]), abs(lifted[1])) != 1:
            lifted[0] += bar_p
        yield lifted


def gen_candidate_polynomials_main(
    degree,
    target_alpha,
    target_lognorm,
    g_coeffs,
    precomputed_coeffs,
    skew,
    original_low_degree_coeffs,
    n_paths,
    n_max_candidates_per_path,
    alpha_tolerance,
    bound_p,
    smallest_divisor_resultant=None,
):
    for name, value in (
        ("n_paths", n_paths),
        ("n_max_candidates_per_path", n_max_candidates_per_path),
    ):
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"{name} must be a positive integer")

    ad = precomputed_coeffs[-1]

    original_g_coeffs = g_coeffs

    original_a_d_minus_3 = original_low_degree_coeffs[-1]

    computed_proj_alpha = projective_alpha(ad)
    LOGGER.debug(
        f"Projective alpha induced by projective primes is {computed_proj_alpha}"
    )

    projective_primes = galois.factors(ad)[0]

    primes_set, bar_p = knapsack_primes(abs(original_a_d_minus_3), bound_p)
    LOGGER.debug(f"bar_p = {bar_p} (product of {primes_set})")

    paths = all_paths(
        target_alpha, primes_set, degree, projective_primes, alpha_tolerance
    )

    counter_path = 0
    for q_ps, alpha_attained in paths:
        counter_candidates_per_path = 0
        path_has_produced = False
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
                candidate[: degree + 1 - len(precomputed_coeffs)],
                precomputed_coeffs,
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
                    LOGGER.debug(
                        f"One candidate rejected because alpha beyond too large: abs({alpha_beyond}) > alpha_tolerance"
                    )
                    continue
                if gcd(*f_coeffs) == 1:
                    LOGGER.debug(
                        "The GCD of the coefficients of f is 1. Moving to linear polynomial generation"
                    )
                    try:
                        gen_g_coeffs = generate_linear_polynomial(
                            f_coeffs,
                            original_g_coeffs,
                            smallest_divisor_resultant or bound_p,
                        )
                    except ValueError:
                        LOGGER.debug(
                            "Linear polynomial generation failed. Moving to the next candidate"
                        )
                        continue
                    LOGGER.debug("Linear Polynomials generated")
                    for g_coeffs in gen_g_coeffs:
                        resultant = linear_resultant_in_Z(
                            f_coeffs, g_coeffs[0], g_coeffs[1]
                        )
                        LOGGER.debug(f"One candidate found. For q_ps = {q_ps}")
                        polynomial = PolynomialPair(
                            abs(int(resultant)), f_coeffs, g_coeffs, updated_skew
                        )  # I put an abs beccause cado cannot parse negative values for n

                        path_has_produced = True
                        counter_candidates_per_path += 1
                        yield {
                            "polynomial": polynomial,
                            "target_alpha": target_alpha,
                            "alpha_beyond": alpha_beyond,
                            "signs": signs,
                            "resultant": resultant,
                            "path_id": counter_path,
                            "path_primes": [int(p) for p in primes_set],
                            "path_roots": list(q_ps),
                            "path_alpha": alpha_attained,
                        }
                        if counter_candidates_per_path >= n_max_candidates_per_path:
                            break
                else:
                    LOGGER.debug(
                        "The GCD of the coefficients of f is not 1. Trying the next candidate"
                    )
                if counter_candidates_per_path >= n_max_candidates_per_path:
                    break
            if counter_candidates_per_path >= n_max_candidates_per_path:
                break

        if path_has_produced:
            counter_path += 1
            LOGGER.info(
                "Path %d/%d produced %d polynomial candidates",
                counter_path,
                n_paths,
                counter_candidates_per_path,
            )
            if counter_path >= n_paths:
                return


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
    n_max_candidates_per_path,
    alpha_tolerance,
    bound_p,
    smallest_divisor_resultant,
):
    LOGGER.debug(f"Creating the folder {folder_candidates} to store the candidates")
    os.makedirs(folder_candidates, exist_ok=True)
    candidates = gen_candidate_polynomials_main(
        degree,
        target_alpha,
        target_lognorm,
        g_coeffs,
        precomputed_coeffs,
        skew,
        original_low_degree_coeffs,
        n_paths,
        n_max_candidates_per_path,
        alpha_tolerance,
        bound_p,
        smallest_divisor_resultant,
    )
    counter = 0
    for i, (path_id, group) in enumerate(
        itertools.groupby(candidates, key=lambda candidate: candidate["path_id"])
    ):
        winner = None
        best_murphy_e = -float("inf")
        tested = 0
        winner_index = None
        for candidate in group:
            polynomial = candidate["polynomial"]
            polynomial.compute_score()
            murphy_e = polynomial.stats.MurphyE
            if not isfinite(murphy_e):
                raise ValueError(f"Non-finite Murphy E on path {path_id}")
            tested += 1
            if winner is None or murphy_e > best_murphy_e:
                winner = candidate
                best_murphy_e = murphy_e
                winner_index = tested - 1

        current_folder = os.path.join(folder_candidates, f"{i}")
        os.makedirs(current_folder, exist_ok=True)

        outfile = os.path.join(current_folder, "forged.poly")
        content = format_output(
            **{
                key: winner[key]
                for key in (
                    "polynomial",
                    "target_alpha",
                    "alpha_beyond",
                    "signs",
                    "resultant",
                )
            }
        )

        with open(outfile, "w") as f:
            f.write(content)
        with open(os.path.join(current_folder, "path.json"), "w") as f:
            json.dump(
                {
                    "path_id": path_id,
                    "path_primes": winner["path_primes"],
                    "path_roots": winner["path_roots"],
                    "path_alpha": winner["path_alpha"],
                    "n_candidates_tested": tested,
                    "winner_candidate_index": winner_index,
                    "MurphyE": best_murphy_e,
                },
                f,
                indent=2,
            )
        LOGGER.info(
            "Path %d: kept candidate %d of %d (Murphy E %.6g); saved to %s",
            path_id,
            winner_index + 1,
            tested,
            best_murphy_e,
            outfile,
        )
        counter += 1
    return counter
