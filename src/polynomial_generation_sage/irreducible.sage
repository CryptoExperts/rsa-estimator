from sage.all import GF, PolynomialRing, ZZ
import itertools
import json
import os


def _check_prime_and_degree(p, d):
    p = ZZ(p)
    d = ZZ(d)

    if not p.is_prime():
        raise ValueError("p must be prime")

    if d < 1:
        raise ValueError("d must be at least 1")

    return int(p), int(d)


def iter_irreducible_polynomials_fp(p, d):
    """
    Iterate over irreducible polynomials of degree exactly d over F_p.

    Parameters
    ----------
    p : prime integer
        The characteristic of the field F_p.

    d : positive integer
        The exact degree of the polynomials.

    var : str
        Variable name for the polynomial ring.

    Yields
    ------
    Sage polynomial
        Irreducible polynomials in F_p[var] of degree exactly d.
    """
    p, d = _check_prime_and_degree(p, d)

    F = GF(p)
    R = PolynomialRing(F, "x")
    x = R.gen()

    # Enumerate all monic polynomials:
    #
    #     x^d + a_{d-1} x^{d-1} + ... + a_1 x + a_0
    #
    # There are p^d such polynomials.
    for coeffs in itertools.product(F, repeat=d):
        f = x**d + sum(c * x**i for i, c in enumerate(coeffs))

        if f.is_irreducible():
            yield f

def irreducible_polynomials_fp(p, d):
    return list(iter_irreducible_polynomials_fp(p, d))


def _polynomial_to_coeff_list(f):
    """
    Convert a polynomial to a list of integer coefficients, low degree first.
    """
    return [int(c) for c in f.list()]


def filter_polynomials(p, d, filter):
    for poly in iter_irreducible_polynomials_fp(p, d):
        if filter(poly):
            yield poly
