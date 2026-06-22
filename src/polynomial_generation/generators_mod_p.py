import itertools
import logging

import galois

LOGGER_FORGE = logging.getLogger("rsa_estimator.pipeline.forge")


def degree_4_q_0(p, _a4, a3):
    for d in galois.irreducible_polys(p, 2):
        for c in galois.irreducible_polys(p, 2):
            if c == d:
                continue  # guarantees square-freeness
            c1 = c.coefficients(order="asc")[1]
            d1 = c.coefficients(order="asc")[2]

            if a3 == c1 + d1:
                yield [], c, d


def degree_4_q_1(p, _a4, a3):
    GF = galois.GF(p)
    for c in galois.irreducible_polys(p, 3):
        c2 = c.coefficients(order="asc")[2]

        r0 = c2 - a3

        yield [galois.Poly([1, -r0], field=GF)], c, GF(1)


def degree_4_q_2(p, _a4, a3):
    GF = galois.GF(p)
    for c in galois.irreducible_polys(p, 2):
        c1 = c.coefficients(order="asc")[1]

        for r0 in GF.elements:
            r1 = c1 - r0 - a3
            if r1 != r0:
                yield (
                    [galois.Poly([1, -r0], field=GF), galois.Poly([1, -r1], field=GF)],
                    c,
                    GF(1),
                )


def degree_4_q_4(p, _a4, a3):
    GF = galois.GF(p)
    for roots in itertools.combinations(GF.elements, 4):
        if a3 == -sum(roots):
            yield [galois.Poly([1, -r], field=GF) for r in roots], GF(1), GF(1)


def degree_5_q_0(p, a4, a3):
    for d in galois.irreducible_polys(p, 3):
        d2 = d.coefficients(order="asc")[2]
        d1 = d.coefficients(order="asc")[1]

        c1 = a4 - d2
        c0 = a3 - d2 * c1 - d1
        c = galois.Poly([1, c1, c0], field=galois.GF(p))
        if c.is_irreducible():
            yield [], c, d


def degree_5_q_1(p, a4, a3):
    GF = galois.GF(p)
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
                yield [galois.Poly([1, -r0], field=GF)], c, d


def degree_5_q_2(p, a4, a3):
    GF = galois.GF(p)
    for c in galois.irreducible_polys(p, 3):
        c2 = c.coefficients(order="asc")[2]
        c1 = c.coefficients(order="asc")[1]
        for r0, r1 in itertools.combinations(GF.elements, 2):
            if -(r0 + r1) + c2 == a4 and a3 == r0 * r1 - (r0 + r1) * c2 + c1:
                yield (
                    [galois.Poly([1, -r0], field=GF), galois.Poly([1, -r1], field=GF)],
                    c,
                    GF(1),
                )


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
                yield (
                    [
                        galois.Poly([1, -r0], field=GF),
                        galois.Poly([1, -r1], field=GF),
                        galois.Poly([1, -r2], field=GF),
                    ],
                    c,
                    GF(1),
                )


def degree_5_q_5(p, a4, a3):
    GF = galois.GF(p)
    for roots in itertools.combinations(GF.elements, 5):
        s = -sum(roots, start=GF(0))
        s_prod = sum(
            [ri * rj for (ri, rj) in itertools.combinations(roots, 2)], start=GF(0)
        )
        if s == a4 and s_prod == a3:
            yield [galois.Poly([1, -ri], field=GF) for ri in roots], GF(1), GF(1)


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
            0: degree_4_q_0,
            1: degree_4_q_1,
            2: degree_4_q_2,
            4: degree_4_q_4,
        },
    }
}


def gen_candidate_mod_p(q_p, p, precomputed_coeffs, degree, with_checks=False):
    LOGGER_FORGE.debug(f"Forging a modular candidate modulo {p} with {q_p} roots")
    GF = galois.GF(p)
    ad = GF(precomputed_coeffs[-1] % p)
    ad_minus_1 = GF(precomputed_coeffs[-2] % p)
    ad_minus_2 = GF(precomputed_coeffs[-3] % p)

    LOGGER_FORGE.debug(
        f"ad = {ad}; ad_minus_one = {ad_minus_1}; ad_minus_two={ad_minus_2}"
    )
    if degree != 5:
        raise NotImplementedError("Only degree=5 is supported for now")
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

    for r, c, d in gen:
        f = c * d
        for lin in r:
            f = f * lin
        # undo the multiplication
        if ad == 0:
            f *= ad_minus_1
        else:
            f *= ad
        if with_checks:
            print(r, c, d)
            assert len(f.roots()) == q_p, (
                f"Polynomial has {len(f.roots())} roots modulo {p}, expected {q_p}"
            )
            assert f.is_square_free()
            if ad != 0:
                assert f.coefficients(order="asc")[4] == ad_minus_1, (
                    f"Error on ad-1: {f.coefficients(order='asc')[4]} vs {ad_minus_1}"
                )
                assert f.degree == degree
            else:
                assert f.degree == degree - 1

            assert f.coefficients(order="asc")[3] == ad_minus_2, (
                f"Error on ad-2: {f.coefficients(order='asc')[3]} vs {ad_minus_2}"
            )
        yield f


###### Testing #####


def test(p, qp, proj):
    gen = FUNCTION_MAP[5][proj][qp]
    GF = galois.GF(p)
    for a4, a3 in itertools.product(GF.elements, repeat=2):
        r, c, d = next(gen(p, a4, a3))
        f = c * d
        for lin in r:
            f = f * lin
        assert len(f.roots()) == qp
        assert f.is_square_free()
        assert f.degree == 5 - int(proj == "projective")
        if proj == "non-projective":
            assert f.coefficients(order="asc")[4] == a4, (
                f"{f.coefficients(order='asc')[4]} vs {a4}"
            )
        assert f.coefficients(order="asc")[3] == a3


def full_test_non_proj():
    for p in [2, 3, 5, 7, 11, 13]:
        for qp in [0, 1, 2, 3, 5]:
            if qp > p - 1:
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
            if qp > p - 1:
                continue
            print(p, qp)
            try:
                test(p, qp, "projective")
            except StopIteration:
                print(f"No solution found for p={p} and qp={qp}")
                continue


if __name__ == "__main__":
    full_test_non_proj()
