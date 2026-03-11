from math import log

from sympy import nextprime


class SignalPruning(Exception):
    pass


def partial_alpha(p, num_root):
    return (1 - num_root / (1 + 1 / p)) * log(p) / (p - 1)


def projective_alpha(p):
    return -1 / (1 + 1 / p) * log(p) / (p - 1)


def bounds_alpha(p, degree):
    alpha_min = partial_alpha(p, min(degree - 2, p))
    alpha_max = partial_alpha(p, 0)
    return alpha_min, alpha_max


def compute_full_bounds_alpha(bound_p, degree):
    acc_min, acc_max = 0, 0
    p = 2
    while p < bound_p:
        alpha_min, alpha_max = bounds_alpha(p, degree)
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


def evaluate_path(path, bound_p):
    primes = all_primes(bound_p)
    assert len(primes) == len(path)
    alpha = 0
    for p, q_p in zip(primes, path):
        alpha += partial_alpha(p, q_p)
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
):
    if current_alpha - target_alpha < current_bound_min:
        raise SignalPruning
    if target_alpha - current_alpha > current_bound_max:
        raise SignalPruning

    current_alpha += partial_alpha(p, q_p)
    current_bound_min -= partial_alpha(p, min(degree - 2, p))
    current_bound_max -= partial_alpha(p, 0)

    p = nextprime(p)
    if p >= bound_p:
        if abs(current_alpha - target_alpha) < threshold:
            yield (current_path, current_alpha)
            return
        raise SignalPruning

    for q_p2 in range(min(degree - 2, p), -1, -1):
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
            )
        except SignalPruning:
            continue

    raise SignalPruning


def build_full_tree_gen(target_alpha, projective_alpha, bound_p, threshold, degree):
    bound_min, bound_max = compute_full_bounds_alpha(bound_p, degree)
    for q_p in range(2, -1, -1):
        try:
            yield from recurse_gen(
                [q_p],
                2,
                q_p,
                projective_alpha,
                target_alpha,
                bound_min,
                bound_max,
                bound_p,
                threshold,
                degree,
            )
        except SignalPruning:
            continue


def all_paths(target_alpha, bound_p, primes_projective, degree):
    best_pure_alpha = compute_full_bounds_alpha(bound_p, degree)[0]
    best_proj_alpha = sum([projective_alpha(p) for p in primes_projective])
    assert best_pure_alpha + best_proj_alpha < target_alpha
    return build_full_tree_gen(target_alpha, best_proj_alpha, bound_p, 0.01, degree=5)
