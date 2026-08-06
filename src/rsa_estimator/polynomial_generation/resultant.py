import galois


def linear_resultant_in_Z(f_coeffs, b, a):
    d = len(f_coeffs) - 1
    res = 0
    for i, ci in enumerate(f_coeffs):
        res += ci * (-b) ** i * a ** (d - i)
    return res


def linear_resultant_mod_p(f_coeffs, b, a, p):
    d = len(f_coeffs) - 1
    Fp = galois.GF(p)

    a = Fp(a)
    b = Fp(b)

    res = Fp(0)

    for i, ci in enumerate(f_coeffs):
        res += Fp(ci % p) * (-b) ** i * a ** (d - i)

    return res
