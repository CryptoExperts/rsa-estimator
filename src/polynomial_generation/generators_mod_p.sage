from sage.all import *
import itertools


def degree_4_q_0(p, _a4, a3):
    for d in iter_irreducible_polynomials_fp(p, 2):
        for c in iter_irreducible_polynomials_fp(p, 2):
            if d == c:
                continue    # guarantees square-freeness
            x = c.variables()[0]

            c1 = c.monomial_coefficient(x)
            d1 = d.monomial_coefficient(x)

            if a3 == c1 + d1:
                yield [], c, d

def degree_4_q_1(p, _a4, a3):
    F = GF(p)
    for c in iter_irreducible_polynomials_fp(p, 3):
        x = c.variables()[0]
        c1 = c.monomial_coefficient(x)
        c2 = c.monomial_coefficient(x^2)

        r0 = c2 - a3

        yield [x-r0], c, F(1)



def degree_4_q_2(p, _a4, a3):
    F = GF(p)
    for c in iter_irreducible_polynomials_fp(p, 2):
        x = c.variables()[0]
        c1 = c.monomial_coefficient(x)

        for r0 in F:
            r1 = c1 - r0 - a3
            if r1 != r0:
                yield [x-r0, x-r1], c, F(1)


def degree_4_q_4(p, _a4, a3):
    F = GF(p)
    R.<x> = F[]
    for roots in itertools.combinations(F, 4):
        if a3 == - sum(roots):
            yield [x-r for r in roots], F(1), F(1)



def degree_5_q_0(p, a4, a3):
    for d in iter_irreducible_polynomials_fp(p, 3):
        x = d.variables()[0]

        d2 = d.monomial_coefficient(x^2)
        d1 = d.monomial_coefficient(x)

        c1 = a4 - d2
        c0 = a3 - d2 * c1 - d1
        c = c0 + c1 * x + x^2
        if c.is_irreducible():
            yield [], c, d


def degree_5_q_1(p, a4, a3):
    F = GF(p)
    for d in iter_irreducible_polynomials_fp(p, 2):
        x = d.variables()[0]
        for c in iter_irreducible_polynomials_fp(p, 2):
            if c == d:
                continue    # avoid square in teh decomposition
            c1 = c.list()[1]
            d1 = d.list()[1]
            c0 = c.list()[0]
            d0 = d.list()[0]

            r0 = c1 + d1 - a4
            if c0 == a3 + r0 * (d1 + c1) - c1 * d1 - d0:
                yield [x - r0], c, d


def degree_5_q_2(p, a4, a3):
    F = GF(p)
    for c in iter_irreducible_polynomials_fp(p, 3):
        x = c.variables()[0]
        c2 = c.list()[2]
        c1 = c.list()[1]
        for r0, r1 in itertools.combinations(F, 2):
            if -(r0 + r1)+c2 == a4 and a3 == r0*r1 - (r0+r1) * c2 + c1:
                yield [x - r0, x-r1], c, F(1)


def degree_5_q_3(p, a4, a3):
    F = GF(p)
    for c in iter_irreducible_polynomials_fp(p, 2):
        x = c.variables()[0]
        c1 = c.list()[1]
        c0 = c.list()[0]
        for r0, r1, r2 in itertools.combinations(F, 3):
            if a4 == c1 - (r0 + r1 + r2) and a3 == r0 * r1 + r1 * r2 + r0 * r2 - c1 * (r0 + r1 + r2) + c0:
                yield [x-r0, x-r1, x-r2], c, F(1)

def degree_5_q_5(p, a4, a3):
    F = GF(p)
    R.<x> = F[]

    for roots in itertools.combinations(F, 5):
        s = -1 * sum(roots)
        s_prod = sum([ri * rj for (ri, rj) in itertools.combinations(roots, 2)])
        if s == a4 and s_prod == a3:
            yield [x - ri for ri in roots], F(1), F(1)

FUNCTION_MAP = {
    5: {
        "non-projective":{
                0 : degree_5_q_0,
                1 : degree_5_q_1,
                2: degree_5_q_2,
                3 : degree_5_q_3,
                5 : degree_5_q_5
            },
        "projective": {
            0: degree_4_q_0,
            1 : degree_4_q_1,
            2 : degree_4_q_2,
            4 : degree_4_q_4
        }
    }
}

def gen_candidate_mod_p(q_p, p, precomputed_coeffs, degree, with_checks=False):
    F = GF(p)
    ad = F(precomputed_coeffs[-1])
    ad_minus_1 = F(precomputed_coeffs[-2])
    ad_minus_2 = F(precomputed_coeffs[-3])

    if degree != 5:
        raise NotImplementedError("Only degree=5 is supported for now")
    if q_p == degree - 1 - int(ad == 0):
        raise ValueError("No candidate is possible with q_p = d-1. This should not happen")

    if ad == 0: # projective case
        assert ad_minus_1 != 0
        # in this case we are looking for a poly of degree d-1 and do the normalization with the second to last
        target_d_minus_2 = ad_minus_2 * ad_minus_1^-1
        gen = FUNCTION_MAP[degree]["projective"][q_p](p, None, target_d_minus_2)
    else: # non projective case
        # Multiply by ad^-1 to fall back on the monic case
        assert ad != 0
        target_d_minus_1, target_d_minus_2 = ad_minus_1 * ad^-1, ad_minus_2 * ad^-1
        gen = FUNCTION_MAP[degree]["non-projective"][q_p](p, target_d_minus_1, target_d_minus_2)



    for r, c, d in gen:
        f = c * d
        for lin in r:
            f = f * lin
        #undo the multiplication
        if ad == 0:
            f *= ad_minus_1
        else:
            f *= ad
        if with_checks:
            assert len(f.roots()) == q_p
            assert f.discriminant() != 0
            if ad != 0:
                assert f.list()[4]== ad_minus_1, f"Error on ad-1: {f.coefficients()[4]} vs {ad_minus_1}"
                assert f.degree() == degree
            else:
                assert f.degree() == degree-1

            assert f.list()[3]== ad_minus_2, f"Error on ad-2: {f.coefficients()[3]} vs {ad_minus_2}"
        yield f


###### Testing #####


def test(p, qp, proj):
    gen = FUNCTION_MAP[5][proj][qp]
    F = GF(p)
    for a4, a3 in itertools.product(F, repeat=2):
        r, c, d = next(gen(p, a4, a3))
        f = c * d
        for lin in r:
            f = f * lin
        assert len(f.roots()) == qp
        assert f.discriminant() != 0
        assert f.degree() == 5 - int(proj == "projective")
        if proj == "non-projective":
            assert f.list()[4]== a4, f"{f.coefficients()[4]} vs {a4}"
        assert f.list()[3]== a3

def full_test_non_proj():
    for p in [2, 3, 5, 7, 11, 13]:
        for qp in [0, 1, 2, 3, 5]:
            if  qp > p-1:
                continue
            print(p, qp)
            try:
                test(p, qp, "non-projective")
            except StopIteration:
                print(f"No solution found for p={p} and qp={qp}")
                continue


def full_test_proj():
    for p in [2, 3, 5, 7, 11, 13]:
        for qp in [0, 1, 2, 4]:
            if qp > p-1:
                continue
            print(p, qp)
            try:
                test(p, qp, "projective")
            except StopIteration:
                print(f"No solution found for p={p} and qp={qp}")
                continue
