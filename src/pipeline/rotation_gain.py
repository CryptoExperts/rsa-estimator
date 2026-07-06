import logging
from math import exp, inf, log, prod, sqrt

LOGGER_LOGNORM = logging.getLogger("rsa_estimator.pipeline.lognorm_estimator")


def compute_l_inf(lognorm):
    # TODO
    pass


def expected_rotation_gain(
    lognorm, f_coeffs, g_coeffs, skew, degree_lambda, norm_margin=0.2
):
    d = len(f_coeffs) - 1
    assert degree_lambda == 1, "Only the case for deg(lambda) == 1 is implemented"
    l_inf = compute_l_inf(lognorm)
    # TODO: check if this is indeed an exp in cado
    # TODO BIS: check if there is a way to move from L2 to Linf
    l_tol = l_inf * exp(norm_margin)

    bounds = []
    for i in range(degree_lambda + 1):
        bounds_i = [-inf, inf]
        for j in range(2):
            # sanity check
            if i + j > d:
                LOGGER_LOGNORM.warning(
                    f"Lambda seems to have an anormalously large degree: {degree_lambda} but degree of f is {d}"
                )
                continue
            bounds_i_j = tuple(
                sorted(
                    [
                        (-l_tol / skew ** (i - d / 2) - f_coeffs[i + j]) / g_coeffs[j],
                        (l_tol / skew ** (i - d / 2) - f_coeffs[i + j]) / g_coeffs[j],
                    ]
                )
            )
            if bounds_i_j[0] > bounds_i[0]:
                bounds_i[0] = bounds_i_j
            if bounds_i_j[1] < bounds_i[1]:
                bounds_i[1] = bounds_i_j
        bounds.append(bounds_i_j)

    size_space = prod([kmax - kmin for kmin, kmax in bounds])
    return -1 * sqrt(2 * log(size_space))
