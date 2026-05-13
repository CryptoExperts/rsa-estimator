from itertools import combinations
from math import exp, log
from random import randint, sample, shuffle

from sympy import nextprime, sieve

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


def gen_set_of_primes(target_bar_p):
    all_primes = list(sieve.primerange(80))
    print(all_primes)
    all_log_primes = [log(p) for p in all_primes]
    small_log_primes = all_log_primes[:5]
    all_log_primes = all_log_primes[5:]
    shuffle(all_log_primes)

    # always keep the 5 first small primes
    target = log(target_bar_p) - sum(small_log_primes)

    lhs = all_log_primes[: len(all_log_primes) // 2]
    rhs = all_log_primes[len(all_log_primes) // 2 :]

    dict_lhs = {
        sum(subset): subset
        for i in range(1, len(lhs))
        for subset in combinations(lhs, i)
    }

    sorted_sums = list(dict_lhs.keys())

    while 1:
        # sample a random subset in rhs:
        l = randint(1, len(rhs))
        subset_rhs = sample(rhs, k=l)
        sum_rhs = sum(subset_rhs)
        # gather the target - value in the tolerance set
        for s in sorted_sums:
            if sum_rhs + s > target:
                primes = small_log_primes + list(dict_lhs[s]) + list(subset_rhs)
                shuffle(primes)
                yield [int(round(exp(x))) for x in primes]
                break


if __name__ == "__main__":
    print(knapsack_primes(10**20))
