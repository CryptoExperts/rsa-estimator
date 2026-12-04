from galois import next_prime


def knapsack_primes(target_bar_p, bound_p):
    bar_p = 1
    knapsack = []
    p = 2
    while p < bound_p and (bar_p * p <= target_bar_p or not knapsack):
        knapsack.append(p)
        bar_p *= p
        p = next_prime(p)
    if not knapsack:
        raise ValueError("bound_p must exceed 2")
    # better to remove the three last one to level q_{d-3} afterwards
    return knapsack, bar_p
