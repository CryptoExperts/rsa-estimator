from math import log

from sympy import nextprime


class SignalPruning(Exception):
    pass


def partial_alpha_affine(p, num_root):
    val = p * num_root / (p * p - 1)
    partial_alpha = (1 / (p - 1) - val) * log(p)
    return partial_alpha


def projective_alpha(p):
    # assumes that this is a simple projective root that propagates nicelyu
    return -log(p) * p / (p * p - 1)


def partial_alpha(p, num_root, projective_primes):
    partial_alpha = partial_alpha_affine(p, num_root) + projective_alpha(p) * int(
        p in projective_primes
    )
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
        p = nextprime(p)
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
):
    p = primes_set[index_p]
    if current_alpha + current_bound_min > target_alpha:
        raise SignalPruning
    if target_alpha - current_alpha > current_bound_max:
        raise SignalPruning

    current_alpha += partial_alpha(p, q_p, projective_primes)
    bounds_partial_alpha = bounds_alpha(p, degree, projective_primes)
    current_bound_min -= bounds_partial_alpha[0]
    current_bound_max -= bounds_partial_alpha[1]

    if index_p + 1 == len(primes_set):
        if abs(current_alpha - target_alpha) < threshold:
            yield (current_path, current_alpha)
        raise SignalPruning
    else:
        p = primes_set[index_p + 1]

    for q_p2 in range(
        min(degree + 1, p - 1)
    ):  # we skip q_p = degree - 1 because impossible to have only d-1 root without having one more. Also we always ket one elkement of Z_p non root for the resultant forging
        if q_p2 == degree - 1:
            continue
        try:
            yield from recurse_gen(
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
            )
        except SignalPruning:
            continue

    raise SignalPruning


def build_full_tree_gen(target_alpha, primes_set, threshold, degree, projective_primes):
    bound_min, bound_max = compute_full_bounds_alpha(
        primes_set, degree, projective_primes
    )
    p = primes_set[0]
    for q_p in range(min(degree, p - 1), -1, -1):
        try:
            yield from recurse_gen(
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
            )
        except SignalPruning:
            continue


class NoValidPaths(Exception):
    def __init__(self, message):
        super().__init__(message)


def all_paths(target_alpha, primes_set, degree, projective_primes):
    best_alpha_possible = compute_full_bounds_alpha(
        primes_set, degree, projective_primes
    )[0]
    if best_alpha_possible >= target_alpha:
        raise NoValidPaths(
            f"No solution possible: target is {target_alpha} but best possible alpha is {best_alpha_possible}"
        )

    print("best possible alpha:", best_alpha_possible)

    return build_full_tree_gen(
        target_alpha,
        primes_set,
        0.01,
        degree,
        projective_primes=projective_primes,
    )
