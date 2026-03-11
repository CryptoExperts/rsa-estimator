from random import sample

from sage.all import *
from sympy import nextprime
from tree import all_primes

BOUND_P = nextprime(20)
DEGREE = 5


def compute_matrix_A(p, q_p):
    # q_p includes the projective root, so we sample one root less
    assert q_p - 2 <= p

    # define the finite field
    Fp = GF(p)

    roots = sample(
        range(1, p), k=q_p - 1
    )  # Let's not use the root in zero as it won't be useful in practice
    A_raw = [[r**i for i in range(DEGREE + 1)] for r in roots]
    A = matrix(Fp, A_raw)
    print(A)
    print(type(A))
    return A


def compute_matrices(num_roots, primes):
    for q_p, p in zip(num_roots, primes):
        A_p = compute_matrix_A(p, q_p)
        K = A_p.right_kernel()
        print(K)
        print(type(K))
        print("base ring:", A_p.base_ring())
        B = [
            vector(A_p.base_ring(), v) for v in K.basis()
        ]  # simpy extract the vectors of the basis
        print(B)
        print(type(B))


def main():
    compute_matrices([4], [7])


if __name__ == "__main__":
    main()
