import hashlib
import logging
import random
from collections import Counter
from math import log

from galois import factors, next_prime

LOGGER = logging.getLogger(__name__)
# Reducing the log level here because the functions in this file are extremely verbose
LOGGER.setLevel(logging.INFO)


class SignalPruning(Exception):
    pass


def partial_alpha_affine(p, num_root):
    val = p * num_root / (p * p - 1)
    partial_alpha = (1 / (p - 1) - val) * log(p)
    return partial_alpha


def partial_projective_alpha(p):
    # assumes that this is a simple projective root that propagates nicelyu
    return -log(p) * p / (p * p - 1)


def projective_alpha(x):
    """Function sum the contributions of all the divisors of x. Assumes that a_d-1 prime with ad"""
    return sum([partial_projective_alpha(p) for p in factors(abs(x))[0]])


def partial_alpha(p, num_root, projective_primes):
    partial_alpha = partial_alpha_affine(p, num_root) + partial_projective_alpha(
        p
    ) * int(p in projective_primes)
    return partial_alpha


def bounds_alpha(p, degree, projective_primes):
    alpha_min = partial_alpha(
        p, min(degree - int(p in projective_primes), p - 1), projective_primes
    )
    alpha_max = partial_alpha(p, 0, projective_primes)
    return alpha_min, alpha_max


def compute_full_bounds_alpha(primes_set, degree, projective_primes):
    acc_min, acc_max = 0, 0
    for p in primes_set:
        alpha_min, alpha_max = bounds_alpha(p, degree, projective_primes)
        acc_min += alpha_min
        acc_max += alpha_max
    return acc_min, acc_max


def all_primes(bound_p):
    p = 2
    primes = []
    while p < bound_p:
        primes.append(p)
        p = next_prime(p)
    return primes


def evaluate_path(path, primes_set, projective_primes):
    assert len(primes_set) == len(path)
    alpha = 0
    for p, q_p in zip(primes_set, path):
        alpha_p = partial_alpha(p, q_p, projective_primes)
        alpha += alpha_p
    return alpha


def recurse_gen(
    current_path,
    index_p,
    q_p,
    current_alpha,
    target_alpha,
    current_bound_min,
    current_bound_max,
    primes_set,
    threshold,
    degree,
    projective_primes,
    prefix_visits,
    seen_paths,
    rng=None,
):
    p = primes_set[index_p]
    if current_alpha + current_bound_min > target_alpha:
        LOGGER.debug(
            f"Pruned this path because current_alpha + current_bound_min > target_alpha ({current_alpha} + {current_bound_min} > {target_alpha})"
        )
        raise SignalPruning
    if target_alpha - current_alpha > current_bound_max:
        LOGGER.debug(
            f"Pruned this path because target_alpha - current_alpha > current_bound_max ({target_alpha} - {current_alpha} > {current_bound_max})"
        )
        raise SignalPruning

    current_alpha += partial_alpha(p, q_p, projective_primes)
    bounds_partial_alpha = bounds_alpha(p, degree, projective_primes)
    current_bound_min -= bounds_partial_alpha[0]
    current_bound_max -= bounds_partial_alpha[1]

    if index_p + 1 == len(primes_set):
        if (
            abs(current_alpha - target_alpha) < threshold
            and tuple(current_path) not in seen_paths
        ):
            return (current_path, current_alpha)
        else:
            LOGGER.debug(
                f"Rejected path {current_path} with alpha = {current_alpha}. target_alpha was {target_alpha}"
            )

        raise SignalPruning
    else:
        p = primes_set[index_p + 1]

    range_q = list(range(min(degree + 1 - int(p in projective_primes), p - 1)))
    range_q = order_children(current_path, range_q, prefix_visits, rng)

    for q_p2 in range_q:  # we skip q_p = degree - 1 because impossible to have only d-1 root without having one more. Also we always ket one element of Z_p non root for the resultant forging. Additionally, if p is projective, we have the head coefficient os zero mod p so we need to remove one root.
        if q_p2 == degree - 1 - int(p in projective_primes):
            continue
        # there are a few edge cases for which we can show that no candidate can exist. We skip them to save time
        if (degree, q_p2, p) in [(5, 3, 5), (5, 5, 7)]:
            continue
        try:
            return recurse_gen(
                current_path + [q_p2],
                index_p + 1,
                q_p2,
                current_alpha,
                target_alpha,
                current_bound_min,
                current_bound_max,
                primes_set,
                threshold,
                degree,
                projective_primes,
                prefix_visits,
                seen_paths,
                rng,
            )
        except SignalPruning:
            continue

    raise SignalPruning


def build_full_tree_gen(
    target_alpha,
    primes_set,
    threshold,
    degree,
    projective_primes,
    prefix_visits,
    seen_paths,
    rng=None,
):
    bound_min, bound_max = compute_full_bounds_alpha(
        primes_set, degree, projective_primes
    )
    p = primes_set[0]

    range_q = list(range(min(degree, p - 1), -1, -1))
    range_q = order_children([], range_q, prefix_visits, rng)

    for q_p in range_q:
        # weird edge case that does not produce any candidate
        if degree == 6 and 2 in projective_primes and q_p == 1:
            continue
        try:
            return recurse_gen(
                [q_p],
                0,
                q_p,
                0.0,
                target_alpha,
                bound_min,
                bound_max,
                primes_set,
                threshold,
                degree,
                projective_primes,
                prefix_visits,
                seen_paths,
                rng,
            )
        except SignalPruning:
            continue


class NoValidPaths(Exception):
    def __init__(self, message):
        super().__init__(message)


def order_children(current_path, choices, prefix_visits, rng=None):
    prefix = tuple(current_path)
    draw = rng.random if rng is not None else random.random
    return sorted(
        choices,
        key=lambda q: (
            prefix_visits[prefix + (q,)],
            draw(),
        ),
    )


def record_path(path, seen_paths, prefix_visits):
    path = tuple(path)
    seen_paths.add(path)
    for depth in range(1, len(path) + 1):
        prefix_visits[path[:depth]] += 1


def all_paths(target_alpha, primes_set, degree, projective_primes, alpha_tolerance):
    LOGGER.info("Starting the generator of roots paths")
    bounds = compute_full_bounds_alpha(primes_set, degree, projective_primes)
    best_alpha_possible, worst_alpha_possible = bounds
    LOGGER.debug(
        f"The best alpha possible is {best_alpha_possible} and the target alpha is {target_alpha}"
    )
    LOGGER.debug(
        f"The worse alpha possible is {worst_alpha_possible} and the target alpha is {target_alpha}"
    )
    if best_alpha_possible >= target_alpha:
        msg = f"The best alpha possible is {best_alpha_possible} but the target alpha is {target_alpha}. Halting"
        LOGGER.error(msg)
        raise NoValidPaths(msg)
    LOGGER.info(f"Starting going through the tree. The tolerance is {alpha_tolerance}")

    seed = int.from_bytes(
        hashlib.sha256(
            f"{[int(p) for p in primes_set]}:{int(degree)}:{[int(p) for p in projective_primes]}".encode()
        ).digest(),
        "big",
    )
    rng = random.Random(seed)

    # we launch several search. In each, we randomize the order of exploration and yield a path
    prefix_visits = Counter()
    seen_paths = set()
    while 1:
        path = build_full_tree_gen(
            target_alpha,
            primes_set,
            alpha_tolerance,
            degree,
            projective_primes,
            prefix_visits,
            seen_paths,
            rng,
        )
        if path is None:
            return
        record_path(tuple(path[0]), seen_paths, prefix_visits)
        yield path
