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
    # print(f"Partial alpha for p = {p} : {partial_alpha} with {num_root} roots")
    # if p in projective_primes:
    #     print("and projective root")
    # else:
    #     print("and NO projective root")
    return partial_alpha


def bounds_alpha(p, degree, projective_primes):
    alpha_min = partial_alpha(
        p, p - 1, projective_primes
    )  # degree - 2 because 3 coeffs are forced, p - 1 because we don't want the polynomial to be zero on the whole field
    alpha_max = partial_alpha(p, 0, projective_primes)
    return alpha_min, alpha_max


def compute_full_bounds_alpha(bound_p, degree, projective_primes):
    acc_min, acc_max = 0, 0
    p = 2
    while p < bound_p:
        alpha_min, alpha_max = bounds_alpha(p, degree, projective_primes)
        acc_min += alpha_min
        acc_max += alpha_max
        p = nextprime(p)
    return acc_min, acc_max


def all_primes(bound_p):
    p = 2
    primes = []
    while p < bound_p:
        primes.append(p)
        p = nextprime(p)
    return primes


def evaluate_path(path, bound_p, projective_primes):
    primes = all_primes(bound_p)
    assert len(primes) == len(path)
    alpha = 0
    for p, q_p in zip(primes, path):
        alpha_p = partial_alpha(p, q_p, projective_primes)
        alpha += alpha_p
    return alpha


def recurse_gen(
    current_path,
    p,
    q_p,
    current_alpha,
    target_alpha,
    current_bound_min,
    current_bound_max,
    bound_p,
    threshold,
    degree,
    projective_primes,
):
    if current_alpha + current_bound_min > target_alpha:
        raise SignalPruning
    if target_alpha - current_alpha > current_bound_max:
        raise SignalPruning

    current_alpha += partial_alpha(p, q_p, projective_primes)
    bounds_partial_alpha = bounds_alpha(p, degree, projective_primes)
    current_bound_min -= bounds_partial_alpha[0]
    current_bound_max -= bounds_partial_alpha[1]

    p = nextprime(p)
    if p >= bound_p:
        if abs(current_alpha - target_alpha) < threshold:
            yield (current_path, current_alpha)
        else:
            raise SignalPruning

    for q_p2 in range(min(degree - 2, p - 1), -1, -1):
        if (
            (p == 5 and q_p2 == degree - 2)
            or (p == 7 and q_p2 == degree - 2)
            or (p == 17 and q_p2 == degree - 2)
            or (p == 53 and q_p2 == degree - 2)
        ):  # TODO : comprendre pourquoi ce cas ne marche jamais
            continue
        try:
            yield from recurse_gen(
                current_path + [q_p2],
                p,
                q_p2,
                current_alpha,
                target_alpha,
                current_bound_min,
                current_bound_max,
                bound_p,
                threshold,
                degree,
                projective_primes,
            )
        except SignalPruning:
            continue

    raise SignalPruning


def build_full_tree_gen(target_alpha, bound_p, threshold, degree, projective_primes):
    bound_min, bound_max = compute_full_bounds_alpha(bound_p, degree, projective_primes)
    for q_p in range(1, -1, -1):
        try:
            yield from recurse_gen(
                [q_p],
                2,
                q_p,
                0.0,
                target_alpha,
                bound_min,
                bound_max,
                bound_p,
                threshold,
                degree,
                projective_primes,
            )
        except SignalPruning:
            continue


def all_paths(target_alpha, bound_p, degree, projective_primes):
    best_alpha_possible = compute_full_bounds_alpha(bound_p, degree, projective_primes)[
        0
    ]
    assert best_alpha_possible < target_alpha
    return build_full_tree_gen(
        target_alpha,
        bound_p,
        0.01,
        degree,
        projective_primes=projective_primes,
    )
