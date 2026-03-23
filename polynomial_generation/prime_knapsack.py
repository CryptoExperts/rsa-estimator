from sympy import nextprime

BOUND_P = 200


def knapsack_primes(target_bar_p):
    bar_p = 1
    knapsack = []
    p = 2
    while p < BOUND_P and bar_p < target_bar_p:
        knapsack.append(p)
        bar_p *= p
        p = nextprime(p)
    if p >= BOUND_P:
        raise ValueError("\\bar p is too high for the p-bound hardcoded in Cado (200)")
    # better to remove the last one to level q_{d-3} afterwards
    knapsack.pop(-1)
    return knapsack


if __name__ == "__main__":
    print(knapsack_primes(10**20))
