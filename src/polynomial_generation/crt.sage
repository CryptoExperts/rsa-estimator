from random import sample, randint
import itertools

from sage.all import *
from sympy import nextprime
from tree import all_primes, all_paths, projective_alpha, evaluate_path, partial_alpha_affine
from math import log10, ceil, sqrt
from prime_knapsack import knapsack_primes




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


def build_matrix_A(p, q_p, precomputed_coeffs, degree):

    # define the finite field
    Fp = GF(p)

    # reduce the precomputed_coeffs modulo p
    precomputed_coeffs = [x % p for x in precomputed_coeffs]

    # sample roots
    roots = sample(
        range(0, p), k=q_p
    )

    A_raw = [[r**i for i in range(degree - 2)] for r in roots]
    b_raw = [ -1 *  sum([coeff * r**(degree - 2 + i) for i, coeff in enumerate(precomputed_coeffs)]) for r in roots]
    A = matrix(Fp, A_raw)
    b = vector(Fp, b_raw)
    return A, b, roots


def gen_candidate_mod_p(q_p, p, precomputed_coeffs, degree):
    target_q_p = q_p
    unknowns = degree - len(precomputed_coeffs) + 1

    Fp = GF(p)
    R = PolynomialRing(Fp, 'x')

    if q_p == 0:
        V = VectorSpace(Fp, unknowns)
        x0 = V.zero_vector()
        B = list(V.basis())
        roots_p = set()
    else:
        if q_p > degree - 2:
            q_p = degree - 2
        A_p, b_p, roots_p = build_matrix_A(p, q_p, precomputed_coeffs, degree)
        x0 = vector(Fp, A_p.solve_right(b_p))
        B = [vector(Fp, v) for v in A_p.right_kernel().basis()]
        roots_p = set(roots_p)

    tail_coeffs = [Fp(ZZ(a)) for a in precomputed_coeffs]
    zero = vector(Fp, [0] * unknowns)

    for c in itertools.product(Fp, repeat=len(B)):
        candidate = x0 + sum((c[i] * B[i] for i in range(len(B))), zero)

        f = R(list(candidate) + tail_coeffs)
        if f.discriminant() == 0:
            # print(f"discriminant is zero modulo {p} with q_p={q_p}")
            continue

        actual_roots = [r for r in Fp if f(r) == 0]
        if len(actual_roots) != target_q_p:
            # print(actual_roots)
            # print(f"p = {p}, actual root: {len(actual_roots)} vs targetroots: {target_q_p}")
            # print("f:", f)
            continue
        # else:
            # print(f"ok for p={p}")
        yield f


def crt_lift_polynomial_dict(poly_dict):
    ps = list(poly_dict.keys())
    bar_p = prod(ps)


    polys = list(poly_dict.values())
    var = polys[0].parent().variable_name()
    dmax = max(f.degree() for f in polys if f != 0)


    R = PolynomialRing(Zmod(bar_p), var)
    x = R.gen()

    coeffs = []
    for i in range(dmax + 1):
        residues = []
        moduli = []
        for p, f in poly_dict.items():
            a = f[i] if i <= f.degree() else 0
            residues.append(ZZ(a))
            moduli.append(ZZ(p))
        c = residues[0]
        m = moduli[0]
        for a, p in zip(residues[1:], moduli[1:]):
            c = crt(c, a, m, p)
            m *= p
        coeffs.append(R.base_ring()(c))

    return R(coeffs)


def generator_is_empty(gen):
    try:
        first = next(gen)
    except StopIteration:
        return True, None
    return False, first

def restart_gen(gen, first):
    yield first
    yield from gen

def gen_candidate_polynomials(q_ps, primes, precomputed_coeffs, degree):
    gens = [
        (p, gen_candidate_mod_p(q_p, p, precomputed_coeffs, degree))
        for q_p, p in zip(q_ps, primes)
    ]

    def rec(i, state):
        if i == len(gens):
            yield crt_lift_polynomial_dict(state)
            return

        p, gen = gens[i]
        for f in gen:
            state[p] = f
            yield from rec(i + 1, state)
            del state[p]

    yield from rec(0, {})

def compute_primes_projective(ad, ad_minus_one):
    result = []
    for p in all_primes(round(sqrt(abs(ad)))):
        if ad % p == 0:
            assert ad_minus_one % p != 0, f"Prime {p} divided a_d, but also a_[d-1]. This is a problem, because the projective root will not behave like a simple root."
            result.append(p)
    return result


def check_resultant(f, g):
    # Compute resultant in ZZ
    res = f.resultant(g)
    return res


def level_coeffs_low_degree(new_coeffs, old_coeffs, bar_p):
    print("enter leveling")
    leveled = []
    for new, old in zip(new_coeffs, old_coeffs):
        tmp = int(new)
        k = ceil((old - tmp) / bar_p - 1)
        tmp += k * bar_p
        leveled.append(tmp)
    return leveled


def roots_mod_n(coeffs, n):
    R = Integers(n)
    P.<x> = PolynomialRing(R)
    f = P(list(coeffs))
    return len([a for a in range(n) if f(R(a)) == 0])





def format_output(f, g, resultant, skew, target_alpha, alpha_beyond, computed_proj_alpha, disc):
    return f"""# Crafted polynomial:
n: {abs(resultant)}
Y0: {g[0]}
Y1: {g[1]}\n""" + "\n".join([f"c{i}: {f[i]}" for i in range(len(f))]) + f"\nskew: {skew}\n# target_alpha: {target_alpha}\n# alpha_beyond: {alpha_beyond}\n# computed_proj_alpha: {computed_proj_alpha}\n# disc = {disc}\n" + "# f(x) = " + "".join([f"{('+' if ci>0 else '-') if i != len(f) - 1 else ''}{abs(ci)}*x^{i}" for i, ci in reversed(list(enumerate(f)))]) + "\n" + f"# g(x) = {g[1]}*x{'+' if g[0]>0 else '-'}{abs(g[0])}"


def compute_alpha_beyond_bound(f_coeffs, bound_p):
    #compute_alpha between bound_p and 2000
    alpha_beyond = 0
    for p in all_primes(2000):
        if p > bound_p:
            q_p = roots_mod_n(f_coeffs, p)
            alpha_beyond += partial_alpha_affine(p, q_p)
    return alpha_beyond



def gen_candidate_polynomials_main(n, degree, target_alpha, g_coeffs, precomputed_coeffs, skew, original_low_degree_coeffs):
    ad = precomputed_coeffs[-1]

    original_a_d_minus_3 = original_low_degree_coeffs[-1]
    bound_p = max(knapsack_primes(abs(original_a_d_minus_3))) + 1  #this is the a_{d-3} of the ropt output
    print("bound_p:", bound_p)
    primes_projective = compute_primes_projective(ad, precomputed_coeffs[-2])
    print("primes_projective:", primes_projective)

    computed_proj_alpha = sum([projective_alpha(p) for p in primes_projective])
    print("computed_proj_alpha", computed_proj_alpha)

    paths = all_paths(target_alpha, bound_p, degree, primes_projective)

    # determine paths in the q_p tree
    primes = all_primes(bound_p)
    for q_ps, alpha_attained in paths:
        assert len(q_ps) == len(primes), f"{q_ps} vs {primes}"
        print(q_ps)
        # run the main solving loop. It produces a generator of candidates that match the requirements
        candidates = gen_candidate_polynomials(q_ps, primes, precomputed_coeffs, degree)

        bar_p = 1
        for p in primes:
            bar_p *= p

        for candidate in candidates :
            coeffs = candidate.coefficients()
            coeffs_low_degrees = level_coeffs_low_degree(candidate[:degree + 1 - len(precomputed_coeffs)], original_low_degree_coeffs, bar_p)
            print("leveling done")
            f_coeffs = [int(c) for c in coeffs_low_degrees]  + [c for c in precomputed_coeffs]

            R = PolynomialRing(ZZ, 'x')
            f = R(f_coeffs)
            g = R(g_coeffs)
            resultant = check_resultant(f, g)
            print("resultant ok")

            alpha_beyond = compute_alpha_beyond_bound(f_coeffs, bound_p)
            print("one candidate found")
            if gcd(f.coefficients()) == 1:
                yield {
                    "f" :  f,
                    "g" : g,
                    "resultant" : resultant,
                    "skew" : skew,
                    "target_alpha": target_alpha,
                    "alpha_beyond" : alpha_beyond,
                    "computed_proj_alpha" : computed_proj_alpha,
                    "disc" : f.disc()
                }


def forge_polynomial(n, degree, target_alpha, g_coeffs, precomputed_coeffs, skew, original_low_degree_coeffs, outfile):
    best = None
    overhead = 1000
    counter = 0
    for candidate in gen_candidate_polynomials_main(n, degree, target_alpha, g_coeffs, precomputed_coeffs, skew, original_low_degree_coeffs):
        counter += 1
        print(counter, candidate["alpha_beyond"])
        if abs(candidate["alpha_beyond"]) < abs(overhead):
            best = candidate
            overhead = candidate["alpha_beyond"]
        if counter > 10:
            print("broken")
            break
    print("best:", best)
    best["f"] = best["f"].coefficients()
    best["g"] = best["g"].coefficients()
    with open(outfile, "w") as f:
        f.write(format_output(**best))


# # Experiment
# if __name__ == "__main__":
#     degree = 6
#     target_alpha = -6.60
#     Y0 =  -1875037491456779688967888
#     Y1 = 1048053528473287031
#     g_coeffs = [Y0, Y1]
#     n=71515244419706848740860139952273518111428422186417170264347574373255381490990376031877573017588908101354038745563912250091407769416860235684066599287
#     ad = 10324440
#     precomputed_coeffs =  [-49605342529374329, -4408859076187, ad]
#     skew = 5119.780
#     original_low_degree_coeffs = [-1379409900710097500607506381595, 3223909018667340723892857912, 975279952150954013407068, 320389490922087063679]

#     forge_polynomial(n, degree, target_alpha, g_coeffs, precomputed_coeffs, skew, original_low_degree_coeffs[-1])



# p = 656267753464579768426283187995650551311667625727502323069494540482069953939
# q =  718479983102134205537218850262614019328541047363538228371749794901212158733
# assert p * q == n
