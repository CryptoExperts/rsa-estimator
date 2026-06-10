from random import sample
from sage.misc.randstate import set_random_seed
import itertools
import time
import secrets
import json
import logging

from sage.all import *
from sympy import nextprime
from tree import all_primes, all_paths, projective_alpha, evaluate_path, partial_alpha_affine, NoValidPaths
from math import log10, ceil, sqrt, floor, log2
from prime_knapsack import knapsack_primes


import os

# Ugly trick to import the code from the main module tree
import sys
sys.path.insert(0, "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src")
from polynomial import PolynomialPair
from logging_local import create_logger


load("./src/polynomial_generation/irreducible.sage")
create_logger()
_ = logging.getLogger("rsa_estimator.pipeline")
LOGGER_FORGE = logging.getLogger("rsa_estimator.pipeline.forge")


load("./src/polynomial_generation/generators_mod_p.sage")

_ = logging.getLogger("rsa_estimator.pipeline")
LOGGER_FORGE = logging.getLogger("rsa_estimator.pipeline.forge")

def crt_vector_multi(vs, ps):
    """
    Combine vectors vs[i] modulo ps[i] (pairwise coprime) into a single vector
    over Z_{prod ps} using iterative CRT.
    """
    assert len(vs) == len(ps) and len(ps) >= 2
    L = len(vs[0])
    assert all(len(v) == L for v in vs)

    M = ps[0]
    cur = [ZZ(int(a)) % M for a in vs[0]]

    for v, p in zip(vs[1:], ps[1:]):
        assert gcd(M, p) == 1
        vp = [ZZ(int(a)) % p for a in v]
        cur = [crt(aM, ap, M, p) for aM, ap in zip(cur, vp)]
        M *= p

    ZM = IntegerModRing(M)
    return vector(ZM, cur)


# def build_matrix_A(p, q_p, precomputed_coeffs, degree):

#     # define the finite field
#     Fp = GF(p)

#     # reduce the precomputed_coeffs modulo p
#     precomputed_coeffs = [x % p for x in precomputed_coeffs]

#     # sample roots
#     roots = sample(
#         range(0, p), k=q_p
#     )

#     A_raw = [[r**i for i in range(degree - 2)] for r in roots]
#     b_raw = [ -1 *  sum([coeff * r**(degree - 2 + i) for i, coeff in enumerate(precomputed_coeffs)]) for r in roots]
#     A = matrix(Fp, A_raw)
#     b = vector(Fp, b_raw)
#     return A, b, roots


# def gen_candidate_mod_p(q_p, p, precomputed_coeffs, degree):
#     target_q_p = q_p
#     unknowns = degree - len(precomputed_coeffs) + 1

#     Fp = GF(p)
#     R = PolynomialRing(Fp, 'x')

#     if q_p == 0:
#         V = VectorSpace(Fp, unknowns)
#         x0 = V.zero_vector()
#         B = list(V.basis())
#         roots_p = set()
#     else:
#         if q_p > degree - 2:
#             q_p = degree - 2
#         A_p, b_p, roots_p = build_matrix_A(p, q_p, precomputed_coeffs, degree)
#         x0 = vector(Fp, A_p.solve_right(b_p))
#         B = [vector(Fp, v) for v in A_p.right_kernel().basis()]
#         roots_p = set(roots_p)

#     tail_coeffs = [Fp(ZZ(a)) for a in precomputed_coeffs]
#     zero = vector(Fp, [0] * unknowns)

#     LOGGER_FORGE.debug(f"Solution space for p={p} path has dimension {len(B)}. The total size is {p * len(B)}")
#     for i, c in enumerate(itertools.product(Fp, repeat=len(B))):
#         candidate = x0 + sum((c[i] * B[i] for i in range(len(B))), zero)

#         f = R(list(candidate) + tail_coeffs)
#         if f.discriminant() == 0:
#             LOGGER_FORGE.debug(f"Candidate {i} ({f}) has discriminant zero mod {p}")
#             continue

#         actual_roots = [r for r in Fp if f(r) == 0]
#         if len(actual_roots) != target_q_p:
#             LOGGER_FORGE.debug(f"Candidate {i} ({f}) has wrong number of roots mod {p}: Expected {target_q_p} but got {len(actual_roots)}")
#             continue
#         LOGGER_FORGE.debug(f"Candidate {i} ({f}) is okay mod {p} and is passsed to the generator")
#         yield f
#
#


def crt_lift_polynomial_dict(poly_dict):
    ps = list(poly_dict.keys())
    bar_p = prod(ps)


    polys = list(poly_dict.values())
    var = polys[0].parent().variable_name()
    dmax = max(f.degree() for f in polys if f != 0)


    R = PolynomialRing(Zmod(bar_p), var)
    x = R.gen()

    coeffs = []
    for i in range(dmax + 1):
        residues = []
        moduli = []
        for p, f in poly_dict.items():
            a = f[i] if i <= f.degree() else 0
            residues.append(ZZ(a))
            moduli.append(ZZ(p))
        c = residues[0]
        m = moduli[0]
        for a, p in zip(residues[1:], moduli[1:]):
            c = crt(c, a, m, p)
            m *= p
        coeffs.append(R.base_ring()(c))
    LOGGER_FORGE.debug(f"Lifted coefficients: {coeffs}")
    return R(coeffs)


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
            LOGGER_FORGE.debug("Lifting a polynomial")
            yield crt_lift_polynomial_dict(state)
            return

        p, gen = gens[i]
        for f in gen:
            state[p] = f
            yield from rec(i + 1, state)
            del state[p]

    yield from rec(0, {})

def compute_primes_projective(ad, ad_minus_one):
    result = []
    for p in all_primes(round(sqrt(abs(ad)))):
        if ad % p == 0:
            assert ad_minus_one % p != 0, f"Prime {p} divided a_d, but also a_[d-1]. This is a problem, because the projective root will not behave like a simple root."
            result.append(p)
    return result


def level_coeffs_low_degree(new_coeffs, old_coeffs, bar_p):
    assert len(list(new_coeffs)) == len(list(old_coeffs))
    l = len(list(old_coeffs))
    for signs in itertools.product([-1, 1], repeat=l):
        for roundup in [True, False]:
            leveled = []
            for sign, new, old in zip(signs, new_coeffs, old_coeffs):
                tmp = int(new)
                k = floor((old - tmp) / bar_p) + int(roundup)
                tmp += sign * k * bar_p
                leveled.append(tmp)
            yield signs, roundup, leveled


def roots_mod_n(coeffs, n):
    R = Integers(n)
    P.<x> = PolynomialRing(R)
    f = P(list(coeffs))
    return len([a for a in range(n) if f(R(a)) == 0])


def format_output(polynomial, target_alpha, alpha_beyond, signs, roundup, resultant):
    return f"""# Crafted polynomial:
{polynomial.to_string()}
# target_alpha: {target_alpha}
# alpha_beyond: {alpha_beyond}
# signs: {signs},
# roundup: {roundup}\n
# resultant: {resultant.factor(limit=100000)}"""


def linear_resultant_mod_p(f_coeffs, b, a, p):
    d = len(f_coeffs) - 1
    Fp = GF(p)

    a = Fp(a)
    b = Fp(b)

    res = Fp(0)

    for i, ci in enumerate(f_coeffs):
        res += Fp(ci) * (-b)**i * a**(d - i)

    return res


def linear_resultant_in_Z(f_coeffs, b, a):
    d = len(f_coeffs) - 1
    res = 0
    for i, ci in enumerate(f_coeffs):
        res += ci * (-b)**i * a**(d - i)
    return res

# TODO: clean that
def generate_linear_polynomial(f_coeffs, original_g_coeffs):
    # sample three coefficients of a linear polynomial of the right sizes
    primes, bar_p = knapsack_primes(min(abs(original_g_coeffs[0]), abs(original_g_coeffs[1])))
    LOGGER_FORGE.info(f"Resultant won't be divisible by: {primes}")

    g_mod_ps = {}
    for p in primes:
        found_mod_p = False
        values = sample(range(p), k=p)
        for a, b in itertools.product(values, repeat=2):
            if a % p == 0:
                continue
            if linear_resultant_mod_p(f_coeffs, b, a, p) != 0:
                Fp = GF(p)
                R = PolynomialRing(Fp, 'x')
                g_mod_ps[p] = R([b, a])
                found_mod_p = True
                break
        if not found_mod_p:
            raise ValueError(f"Impossible to find a linear polynomial with nonzero resultant mod {p}")
    poly_lifted = crt_lift_polynomial_dict(g_mod_ps)
    LOGGER_FORGE.info(f"Linear polynomial lifted: {poly_lifted}")
    # level the degree-zero coefficient byy multiple of \bar P
    ROUNDUP=True
    old_degree_0_coeff = original_g_coeffs[0]
    current_degree_0_coeff = int(poly_lifted.coefficients()[0])
    k = floor((old_degree_0_coeff - current_degree_0_coeff) / bar_p) + int(ROUNDUP)
    current_degree_0_coeff += k * bar_p
    return [current_degree_0_coeff, int(poly_lifted.coefficients()[1])]

def compute_alpha_beyond_bound(f_coeffs, primes_set):
    #compute_alpha between bound_p and 2000
    alpha_beyond = 0
    for p in all_primes(2000):
        if p not in primes_set:
            q_p = roots_mod_n(f_coeffs, p)
            alpha_beyond += partial_alpha_affine(p, q_p)
    return alpha_beyond


def gen_candidate_polynomials_main(n, degree, target_alpha, g_coeffs, precomputed_coeffs, skew, original_low_degree_coeffs, N_PATHS, alpha_tolerance):
    ad = precomputed_coeffs[-1]

    original_g_coeffs = g_coeffs

    original_a_d_minus_3 = original_low_degree_coeffs[-1]

    primes_projective = compute_primes_projective(ad, precomputed_coeffs[-2])

    computed_proj_alpha = sum([projective_alpha(p) for p in primes_projective])
    LOGGER_FORGE.debug(f"Projective alpha induced by projective primes {primes_projective} is {computed_proj_alpha}")

    primes_set, bar_p = knapsack_primes(abs(original_a_d_minus_3))
    LOGGER_FORGE.debug(f"bar_p = {bar_p} (product of {primes_set})")

    paths = all_paths(target_alpha, primes_set, degree, primes_projective, alpha_tolerance)

    counter_path = 0
    for q_ps, alpha_attained in paths:
        path_has_produced = False
        if counter_path >= N_PATHS:
            return
        LOGGER_FORGE.debug(f"""One valid path found with roots: {[f"{p}:{qp}" for qp, p in zip(q_ps, primes_set)]}; alpha_attained: {alpha_attained}""")
        assert len(q_ps) == len(primes_set), f"{q_ps} vs {primes_set}"

        # run the main solving loop. It produces a generator of candidates that match the requirements
        LOGGER_FORGE.debug("Beginning to generate polynomials with this path")
        candidates = gen_candidate_polynomials(q_ps, primes_set, precomputed_coeffs, degree)

        for candidate in candidates :
            coeffs = candidate.coefficients()
            LOGGER_FORGE.debug(f"Trying the candidate (non randomized for now): {candidate}")
            for (signs, roundup, coeffs_low_degrees) in level_coeffs_low_degree(candidate[:degree + 1 - len(precomputed_coeffs)], original_low_degree_coeffs, bar_p):
                f_coeffs = [int(c) for c in coeffs_low_degrees]  + [c for c in precomputed_coeffs]
                alpha_beyond = compute_alpha_beyond_bound(f_coeffs, primes_set)
                if abs(alpha_beyond) > alpha_tolerance:
                    LOGGER_FORGE.info(f"One candidate rejected because alpha beyond too large: abs({alpha_beyond}) > alpha_tolerance")
                    continue
                if gcd(f_coeffs) == 1 :
                    while 1:
                        try:
                            g_coeffs = generate_linear_polynomial(
                                f_coeffs,
                                original_g_coeffs,
                            )
                        except ValueError:
                            continue
                        resultant = linear_resultant_in_Z(f_coeffs, g_coeffs[0], g_coeffs[1])
                        break
                    LOGGER_FORGE.info(f"One candidate found. For q_ps = {q_ps}")
                    candidate = PolynomialPair(abs(int(resultant)), f_coeffs, g_coeffs, skew)   # I put an abs beccause cado cannot parse negative values for n

                    # recompute optimal skewness with the formula
                    # candidate.recompute_best_skewness()
                    #
                    path_has_produced = True
                    yield {
                        "polynomial" :  candidate,
                        "target_alpha": target_alpha,
                        "alpha_beyond" : alpha_beyond,
                        "signs": signs,
                        "roundup": roundup,
                        "resultant": resultant
                    }
            if path_has_produced:
                LOGGER_FORGE.info("Counter path incermented")
                counter_path += 1
                break


def forge_polynomial(
    n,
    degree,
    target_alpha,
    g_coeffs,
    precomputed_coeffs,
    skew,
    original_low_degree_coeffs,
    folder_candidates,
    N_PATHS,
    alpha_tolerance
):
    LOGGER_FORGE.info("logger in sage is alive")
    LOGGER_FORGE.info(f"Creating the folder {folder_candidates} to store the candidates")
    os.makedirs(folder_candidates, exist_ok=True)
    counter = 0
    for i, candidate in enumerate(gen_candidate_polynomials_main(
        n,
        degree,
        target_alpha,
        g_coeffs,
        precomputed_coeffs,
        skew,
        original_low_degree_coeffs,
        N_PATHS,
        alpha_tolerance
    )):

        current_folder = os.path.join(folder_candidates, f"{i}")
        os.makedirs(current_folder, exist_ok=True)

        outfile = os.path.join(current_folder, "forged.poly")
        content = format_output(**candidate)

        LOGGER_FORGE.info(f"Candidate {i} has been stored in {outfile}! TODO: Add more infos about the candidate in this log message.")
        with open(outfile, "w") as f:
            f.write(content)
        counter += 1
    print(json.dumps({"result" : str(counter)}))
