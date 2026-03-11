from random import sample

from sage.all import *
from sympy import nextprime
from tree import all_primes, all_paths
from math import log10, ceil, sqrt
from prime_knapsack import knapsack_primes

BOUND_P = nextprime(20)
DEGREE = 5


def compute_roots_n(p, q, n, coeffs_f):
    Rn = Integers(n)
    P.<x> = PolynomialRing(Rn)

    f = sum([int(c) * x**i for i, c in enumerate(coeffs_f)])
    #f = c5*x^5 + c4*x^4 + c3*x^3 + c2*x^2 + c1*x + c0

    # roots mod p
    Rp = GF(p)
    Pp.<x> = PolynomialRing(Rp)
    fp = f.change_ring(Rp)
    roots_p = [int(r) for r in fp.roots(multiplicities=False)]

    # roots mod q
    Rq = GF(q)
    Pq.<x> = PolynomialRing(Rq)
    fq = f.change_ring(Rq)
    roots_q = [int(r) for r in fq.roots(multiplicities=False)]

    # CRT recombination: every pair gives a root mod n
    roots_n = [crt(rp, rq, p, q) for rp in roots_p for rq in roots_q]

    # optional: unique + as elements of Z/nZ
    roots_n = [Rn(r) for r in sorted(set(roots_n))]

    return roots_n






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


def build_matrix_A(p, q_p, precomputed_coeffs):

    # define the finite field
    Fp = GF(p)

    # reduce the precomputed_coeffs modulo p
    precomputed_coeffs = [x % p for x in precomputed_coeffs]

    # sample roots
    roots = sample(
        range(0, p), k=q_p
    )  # Let's not use the root in zero as it won't be useful in practice

    A_raw = [[r**i for i in range(DEGREE - 2)] for r in roots]
    b_raw = [ -1 *  sum([coeff * r**(DEGREE - 2 + i) for i, coeff in enumerate(precomputed_coeffs)]) for r in roots]
    A = matrix(Fp, A_raw)
    b = vector(Fp, b_raw)
    return A, b, roots


def solve_kernels(num_roots, primes, precomputed_coeffs):
    kernels = []
    roots = []

    for q_p, p in zip(num_roots, primes):
        A_p, b_p, roots_p = build_matrix_A(p, q_p, precomputed_coeffs)

        K = A_p.solve_right(b_p)
        # while not K:
        #     A_p, b_p, roots_p = build_matrix_A(p, q_p, precomputed_coeffs)
        #     print(K)
        #     K = A_p.solve_right(b_p)

        roots.append(roots_p)

        # Normalize output:
        # - if K is a vector -> wrap it as a 1-element basis
        # - if K is an affine/subspace solution object -> take its basis vectors
        if hasattr(K, "basis"):  # solution space / module / vector space
            B = [vector(A_p.base_ring(), v) for v in K.basis()]
        else:  # assume it's a single solution vector
            B = [vector(A_p.base_ring(), K)]

        kernels.append(B)

    return kernels, roots

def lift_kernel(kernels, ps):
    """
    Lift each kernel[i] (mod ps[i]) into Z_{prod ps} with 0 mod ps[j!=i].
    Expects: len(kernel) == len(ps)
    """
    if len(kernels) != len(ps):
        raise ValueError(f"Expected {len(ps)} kernel vectors, got {len(kernels)}")

    # compute the largest number of vectors of a kernel
    max_size = max([len(k) for k in kernels])
    zeros = tuple([0 for _ in range(DEGREE+1)])
    for k in kernels:
        missing_members = max_size - len(k)
        for _ in range(missing_members):
            k.append(zeros)

    out = []
    for d_i in range(max_size):
        flattened = [k[d_i] for k in kernels]
        out.append(crt_vector_multi(flattened, list(ps)))
    return out

def main(q_ps, primes, precomputed_coeffs):
    assert len(precomputed_coeffs)
    kernels, roots = solve_kernels(q_ps, primes, precomputed_coeffs)
    return lift_kernel(kernels, primes)



def filter_primes(q_ps, primes):
    assert len(q_ps) == len(primes)

    return [q_p for q_p in q_ps if q_p], [p for i, p in enumerate(primes) if q_ps[i]]


def compute_primes_projective(ad):
    result = []
    for p in all_primes(round(sqrt(ad))):
        if ad % p == 0:
            result.append(p)
    return result


def check_resultant(f_coeffs, g_coeffs, n):
    # Integer polynomial ring
    P.<x> = PolynomialRing(ZZ)

    # Build polynomials over ZZ
    f = P(f_coeffs)
    g = P(g_coeffs)

    # Compute resultant in ZZ
    res = f.resultant(g)
    print("Resultant: ",  res)
    print(log10(abs(res)))
    return res


def level_coeffs_low_degree(new_coeffs, old_coeffs, bar_p):
    print("bar_p", bar_p)
    leveled = []
    for new, old in zip(new_coeffs[:-1], old_coeffs[:-1]):
        if old <0:
            tmp = -int(new)
            while tmp > old:
                tmp = tmp - bar_p
        else:
            tmp = int(new)
            while tmp < old:
                tmp = tmp + bar_p
        leveled.append(tmp)
    return leveled + [int(new_coeffs[-1])]

if __name__ == "__main__":
    target_alpha = -5.18

    Y0 =  -23344298579402514508
    Y1 = 3073956649223
    g = [Y0, Y1]

    p = 76338182158569938508149201559148938176864115264827
    q =  81582586502029525272299296762091128258313986129867
    n = 6227866349359218994572968163430960616437078010464635289989059048357872113701364903491720027519288009
    assert p * q == n

    ad = 115200
    #precomputed coeffs: de d-2 a d
    precomputed_coeffs = [-8036607616023, -1335636864, ad]

    #original_low_degrees coeffs: from 0 to d-3
    original_low_degree_coeffs = [-20788451592904166815896, 61007291863479939533, 13170561547595470]

    bound_p = max(knapsack_primes(13170561547595470)) + 1  #this is the a_{d-3} of the ropt output
    primes_projective = compute_primes_projective(ad)


    resultant = -1
    paths = all_paths(target_alpha, bound_p, primes_projective, DEGREE)

    primes = all_primes(bound_p)
    q_ps, alpha_attained = next(paths)

    assert len(q_ps) == len(primes), f"{q_ps} vs {primes}"

    # filter the zeroes
    q_ps, primes = filter_primes(q_ps, primes)

    coeffs_low_degrees = main(q_ps, primes, precomputed_coeffs)
    assert len(coeffs_low_degrees) == 1
    coeffs_low_degrees = coeffs_low_degrees[0]

    assert len(coeffs_low_degrees) == len(original_low_degree_coeffs)
    bar_p = 1
    for p in primes:
        bar_p *= p
    coeffs_low_degrees = level_coeffs_low_degree(coeffs_low_degrees, original_low_degree_coeffs, bar_p)



    f = [int(c) for c in coeffs_low_degrees]  + [c for c in precomputed_coeffs]

    resultant = check_resultant(f, g, n)

    print(f)
