from galois import next_prime



def knapsack_primes(target_bar_p, bound_p):
    bar_p = 1
    knapsack = []
    p = 2
    while p < bound_p and bar_p < target_bar_p:
        knapsack.append(p)
        bar_p *= p
        p = next_prime(p)
    if p >= bound_p:
        raise ValueError("\\bar p is too high for the p-bound hardcoded in Cado (2000)")
    # better to remove the last one to level q_{d-3} afterwards
    last_p = knapsack.pop(-1)
    bar_p //= last_p
    return knapsack, bar_p
