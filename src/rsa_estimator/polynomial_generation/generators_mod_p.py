import itertools
import logging
from math import prod

import galois

LOGGER = logging.getLogger(__name__)


def prod_roots(r):
    GF = type(r[0])
    return prod(galois.Poly([1, -ri], field=GF) for ri in r)


def degree_4_q_0(p, a3, a2):
    for d in galois.irreducible_polys(p, 2):
        for c in galois.irreducible_polys(p, 2):
            if c == d:
                continue  # guarantees square-freeness
            c1 = c.coefficients(order="asc")[1]
            c0 = c.coefficients(order="asc")[0]
            d1 = d.coefficients(order="asc")[1]
            d0 = d.coefficients(order="asc")[0]

            if a3 == c1 + d1 and a2 == c0 + d0 + c1 * d1:
                yield c * d


def degree_4_q_1(p, a3, a2):
    for c in galois.irreducible_polys(p, 3):
        c2 = c.coefficients(order="asc")[2]
        c1 = c.coefficients(order="asc")[1]

        r0 = c2 - a3

        if a2 == c2 - r0 * c1:
            yield prod_roots([r0]) * c


def degree_4_q_2(p, a3, a2):
    GF = galois.GF(p)
    for c in galois.irreducible_polys(p, 2):
        c1 = c.coefficients(order="asc")[1]
        c0 = c.coefficients(order="asc")[0]
        for r0 in GF.elements:
            r1 = c1 - r0 - a3
            if r1 != r0 and a2 == r0 * r1 - c1 * (r0 + r1) + c0:
                yield c * prod_roots([r0, r1])


def degree_4_q_4(p, a3, a2):
    GF = galois.GF(p)
    for roots in itertools.combinations(GF.elements, 4):
        sum_prod = sum(
            [ri * rj for ri, rj in itertools.combinations(roots, r=2)], start=GF(0)
        )
        if a3 == -sum(roots, start=GF(0)) and a2 == sum_prod:
            yield prod_roots(roots)


def degree_5_q_0(p, a4, a3):
    for d in galois.irreducible_polys(p, 3):
        d2 = d.coefficients(order="asc")[2]
        d1 = d.coefficients(order="asc")[1]

        c1 = a4 - d2
        c0 = a3 - d2 * c1 - d1
        c = galois.Poly([1, c1, c0], field=galois.GF(p))
        if c.is_irreducible():
            yield c * d


def degree_5_q_1(p, a4, a3):
    for d in galois.irreducible_polys(p, 2):
        for c in galois.irreducible_polys(p, 2):
            if c == d:
                continue  # avoid squares in the decomposition
            c1 = c.coefficients(order="asc")[1]
            d1 = d.coefficients(order="asc")[1]
            c0 = c.coefficients(order="asc")[0]
            d0 = d.coefficients(order="asc")[0]

            r0 = c1 + d1 - a4
            if c0 == a3 + r0 * (d1 + c1) - c1 * d1 - d0:
                yield prod_roots([r0]) * c * d


def degree_5_q_2(p, a4, a3):
    GF = galois.GF(p)
    for c in galois.irreducible_polys(p, 3):
        c2 = c.coefficients(order="asc")[2]
        c1 = c.coefficients(order="asc")[1]
        for r0, r1 in itertools.combinations(GF.elements, 2):
            if -(r0 + r1) + c2 == a4 and a3 == r0 * r1 - (r0 + r1) * c2 + c1:
                yield prod_roots([r0, r1]) * c


def degree_5_q_3(p, a4, a3):
    GF = galois.GF(p)
    for c in galois.irreducible_polys(p, 2):
        c0 = c.coefficients(order="asc")[0]
        c1 = c.coefficients(order="asc")[1]
        for r0, r1, r2 in itertools.combinations(GF.elements, 3):
            if (
                a4 == c1 - (r0 + r1 + r2)
                and a3 == r0 * r1 + r1 * r2 + r0 * r2 - c1 * (r0 + r1 + r2) + c0
            ):
                yield prod_roots([r0, r1, r2]) * c


def degree_5_q_5(p, a4, a3):
    GF = galois.GF(p)
    for roots in itertools.combinations(GF.elements, 5):
        s = -sum(roots, start=GF(0))
        s_prod = sum(
            [ri * rj for (ri, rj) in itertools.combinations(roots, 2)], start=GF(0)
        )
        if s == a4 and s_prod == a3:
            yield prod_roots(roots)


### For the degree 5 projective, we call the degree_4 one but we are only interested in the value of a3
def degree_5_q_0_proj(p, _placeholder, a3):
    GF = galois.GF(p)
    for a2 in GF.elements:
        yield from degree_4_q_0(p, a3, a2)


def degree_5_q_1_proj(p, _placeholder, a3):
    GF = galois.GF(p)
    for a2 in GF.elements:
        yield from degree_4_q_1(p, a3, a2)


def degree_5_q_2_proj(p, _placeholder, a3):
    GF = galois.GF(p)
    for a2 in GF.elements:
        yield from degree_4_q_2(p, a3, a2)


def degree_5_q_4_proj(p, _placeholder, a3):
    GF = galois.GF(p)
    for a2 in GF.elements:
        yield from degree_4_q_4(p, a3, a2)


def degree_6_q_0(p, a5, a4):
    GF = galois.GF(p)
    # config 3 + 3
    for d in galois.irreducible_polys(p, 3):
        d2 = d.coefficients(order="asc")[2]
        d1 = d.coefficients(order="asc")[1]

        c2 = a5 - d2
        c1 = a4 - c2 * d2 - d1

        for c0 in GF.elements:
            c = galois.Poly([1, c2, c1, c0], field=GF)
            if c.is_irreducible() and c != d:
                yield c * d
    # config 2 + 2 + 2
    for e in galois.irreducible_polys(p, 2):
        e1 = e.coefficients(order="asc")[1]
        e0 = e.coefficients(order="asc")[0]
        for d in galois.irreducible_polys(p, 2):
            if d == e:
                continue
            d1 = d.coefficients(order="asc")[1]
            d0 = d.coefficients(order="asc")[0]

            c1 = a5 - d1 - e1
            c0 = a4 - d0 - e0 - c1 * d1 - d1 * e1 - c1 * e1
            c = galois.Poly([1, c1, c0], field=GF)
            if c.is_irreducible() and c != d and c != e:
                yield c * d * e


def degree_6_q_1(p, a5, a4):
    GF = galois.GF(p)
    for r0 in GF.elements:
        for d in galois.irreducible_polys(p, 3):
            d2 = d.coefficients(order="asc")[2]
            d1 = d.coefficients(order="asc")[1]

            c1 = a5 + r0 - d2
            c0 = a4 - d1 - c1 * d2 + r0 * (d2 + c1)
            c = galois.Poly([1, c1, c0], field=galois.GF(p))
            if c.is_irreducible():
                yield prod_roots([r0]) * c * d


def degree_6_q_2(p, a5, a4):
    GF = galois.GF(p)
    for d in galois.irreducible_polys(p, 2):
        d1 = d.coefficients(order="asc")[1]
        d0 = d.coefficients(order="asc")[0]
        for r0, r1 in itertools.combinations(GF.elements, 2):
            c1 = a5 - d1 + r0 + r1
            c0 = a4 - d0 + (d1 + c1) * (r0 + r1) - r0 * r1 - c1 * d1
            c = galois.Poly([1, c1, c0], field=galois.GF(p))
            if c != d and c.is_irreducible():
                yield prod_roots([r0, r1]) * c * d


def degree_6_q_3(p, a5, a4):
    GF = galois.GF(p)
    for r0, r1, r2 in itertools.combinations(GF.elements, 3):
        c2 = a5 + r0 + r1 + r2
        c1 = a4 + c2 * (r0 + r1 + r2) - (r0 * r1 + r1 * r2 + r0 * r2)
        for c0 in GF.elements:
            c = galois.Poly([1, c2, c1, c0], field=GF)
            if c.is_irreducible():
                yield prod_roots([r0, r1, r2]) * c


def degree_6_q_4(p, a5, a4):
    GF = galois.GF(p)
    for roots in itertools.combinations(GF.elements, 4):
        s = sum(roots, start=GF(0))
        s_prod = sum(
            [ri * rj for (ri, rj) in itertools.combinations(roots, 2)], start=GF(0)
        )
        c1 = a5 + s
        c0 = a4 + c1 * s - s_prod
        c = galois.Poly([1, c1, c0], field=GF)
        if c.is_irreducible():
            yield prod_roots(roots) * c


def degree_6_q_6(p, a5, a4):
    GF = galois.GF(p)
    for roots in itertools.combinations(GF.elements, 6):
        s = sum(roots, start=GF(0))
        s_prod = sum(
            [ri * rj for (ri, rj) in itertools.combinations(roots, 2)], start=GF(0)
        )
        if a5 == -s and s_prod == a4:
            yield prod_roots(roots)


### For the degree 6 projective, we call the degree_5 one but we are only interested in the value of a4 (and that a5 is non zero)
def degree_6_q_0_proj(p, _placeholder, a4):
    GF = galois.GF(p)
    for a3 in GF.elements:
        yield from degree_5_q_0(p, a4, a3)


def degree_6_q_1_proj(p, _placeholder, a4):
    GF = galois.GF(p)
    for a3 in GF.elements:
        yield from degree_5_q_1(p, a4, a3)


def degree_6_q_2_proj(p, _placeholder, a4):
    GF = galois.GF(p)
    for a3 in GF.elements:
        yield from degree_5_q_2(p, a4, a3)


def degree_6_q_3_proj(p, _placeholder, a4):
    GF = galois.GF(p)
    for a3 in GF.elements:
        yield from degree_5_q_3(p, a4, a3)


def degree_6_q_5_proj(p, _placeholder, a4):
    GF = galois.GF(p)
    for a3 in GF.elements:
        yield from degree_5_q_5(p, a4, a3)


FUNCTION_MAP = {
    5: {
        "non-projective": {
            0: degree_5_q_0,
            1: degree_5_q_1,
            2: degree_5_q_2,
            3: degree_5_q_3,
            5: degree_5_q_5,
        },
        "projective": {
            0: degree_5_q_0_proj,
            1: degree_5_q_1_proj,
            2: degree_5_q_2_proj,
            4: degree_5_q_4_proj,
        },
    },
    6: {
        "non-projective": {
            0: degree_6_q_0,
            1: degree_6_q_1,
            2: degree_6_q_2,
            3: degree_6_q_3,
            4: degree_6_q_4,
            6: degree_6_q_6,
        },
        "projective": {
            0: degree_6_q_0_proj,
            1: degree_6_q_1_proj,
            2: degree_6_q_2_proj,
            3: degree_6_q_3_proj,
            5: degree_6_q_5_proj,
        },
    },
}


def gen_candidate_mod_p(q_p, p, precomputed_coeffs, degree, with_checks=False):
    LOGGER.debug(f"Forging a modular candidate modulo {p} with {q_p} roots")
    GF = galois.GF(p)
    ad = GF(precomputed_coeffs[-1] % p)
    ad_minus_1 = GF(precomputed_coeffs[-2] % p)
    ad_minus_2 = GF(precomputed_coeffs[-3] % p)

    LOGGER.debug(f"ad = {ad}; ad_minus_one = {ad_minus_1}; ad_minus_two={ad_minus_2}")
    if q_p == degree - 1 - int(ad == 0):
        raise ValueError(
            "No candidate is possible with q_p = d-1. This should not happen"
        )

    if ad == 0:  # projective case
        assert ad_minus_1 != 0
        # in this case we are looking for a poly of degree d-1 and do the normalization with the second to last
        target_d_minus_2 = ad_minus_2 / ad_minus_1
        gen = FUNCTION_MAP[degree]["projective"][q_p](p, None, target_d_minus_2)
    else:  # non projective case
        # Multiply by ad^-1 to fall back on the monic case
        assert ad != 0
        target_d_minus_1, target_d_minus_2 = ad_minus_1 / ad, ad_minus_2 / ad
        gen = FUNCTION_MAP[degree]["non-projective"][q_p](
            p, target_d_minus_1, target_d_minus_2
        )

    for f in gen:
        if ad == 0:
            f *= ad_minus_1
        else:
            f *= ad
        if with_checks:
            assert len(f.roots()) == q_p, (
                f"Polynomial has {len(f.roots())} roots modulo {p}, expected {q_p}"
            )
            assert f.is_square_free()
            assert f.coefficients(order="asc")[degree - 1] == ad_minus_1, (
                f"Error on ad-1: {f.coefficients(order='asc')[degree - 1]} vs {ad_minus_1}"
            )
            if ad != 0:
                assert f.degree == degree
            else:
                assert f.degree == degree - 1

            assert f.coefficients(order="asc")[degree - 2] == ad_minus_2, (
                f"Error on ad-2: {f.coefficients(order='asc')[degree - 2]} vs {ad_minus_2}"
            )
        yield f


###### Testing #####


def test_d_5(p, qp, proj):
    gen = FUNCTION_MAP[5][proj][qp]
    GF = galois.GF(p)
    for a4, a3 in itertools.product(GF.elements, repeat=2):
        generator = gen(p, a4, a3)
        print(f"(a4, a3) = ({a4}, {a3})")
        counter = 0
        for f in generator:
            counter += 1
            assert len(f.roots()) == qp, f"Got {len(f.roots())} roots but expected {qp}"
            assert f.is_square_free()
            assert f.degree == 5 - int(proj == "projective")
            if proj == "non-projective":
                assert f.coefficients(order="asc")[4] == a4, (
                    f"{f.coefficients(order='asc')[4]} vs {a4}"
                )
            assert f.coefficients(order="asc")[3] == a3, (
                f"{f.coefficients(order='asc')[3]} vs {a3}"
            )
        if counter == 0:
            print(f"No solution found for p={p} and qp={qp}")


def full_test_non_proj_5():
    for p in [2, 3, 5, 7, 11, 13]:
        for qp in [0, 1, 2, 3, 5]:
            if qp > p - 1:
                continue
            print(p, qp)
            try:
                test_d_5(p, qp, "non-projective")
            except StopIteration:
                print(f"No solution found for p={p} and qp={qp}")
                continue


def full_test_proj_5():
    for p in [2, 3, 5, 7, 11, 13]:
        for qp in [0, 1, 2, 4]:
            if qp > p - 1:
                continue
            print(p, qp)
            try:
                test_d_5(p, qp, "projective")
            except StopIteration:
                print(f"No solution found for p={p} and qp={qp}")
                continue


def test_d_6(p, qp, proj):
    gen = FUNCTION_MAP[6][proj][qp]
    GF = galois.GF(p)
    for a5, a4 in itertools.product(GF.elements, repeat=2):
        generator = gen(p, a5, a4)
        print(f"(a5, a4) = ({a5}, {a4})")
        counter = 0
        for f in generator:
            counter += 1
            assert len(f.roots()) == qp, f"Got {len(f.roots())} roots but expected {qp}"
            assert f.is_square_free()
            assert f.degree == 6 - int(proj == "projective")
            if proj == "non-projective":
                assert f.coefficients(order="asc")[5] == a5, (
                    f"{f.coefficients(order='asc')[5]} vs {a5}"
                )
            assert f.coefficients(order="asc")[4] == a4, (
                f"{f.coefficients(order='asc')[4]} vs {a4}"
            )
        if counter == 0:
            print(f"No solution found for p={p} and qp={qp}")


def full_test_non_proj_6():
    for p in [2, 3, 5, 7, 11, 13]:
        for qp in [0, 1, 2, 3, 4, 6]:
            if qp > p - 1:
                continue
            print(p, qp)
            test_d_6(p, qp, "non-projective")


def full_test_proj_6():
    for p in [2, 3, 5, 7, 11, 13]:
        for qp in [0, 1, 2, 3, 5]:
            if qp > p - 1:
                continue
            test_d_6(p, qp, "projective")


if __name__ == "__main__":
    full_test_proj_6()
