import logging
from math import exp, inf, log, prod, sqrt

from scipy.stats import linregress

LOGGER = logging.getLogger(__name__)


def compute_l_inf(df, degree):
    # compute a regression between lognorm and loginf to get a rough constant between both
    coeff_cols = [f"opt_c{i}" for i in range(degree + 1)]

    loginf = df.apply(
        lambda row: max(
            log(abs(row[c]) * row["opt_skew"] ** (i - degree / 2))
            for i, c in enumerate(coeff_cols)
        ),
        axis=1,
    )
    return loginf


def predict_l_inf(df, expected_lognorm, degree):
    reg = linregress(
        df["opt_lognorm"], df["opt_loginf"], alternative="greater", nan_policy="raise"
    )
    LOGGER.info(
        f"Regression between lognorm and loginf has a Pearson correlation coefficient of {reg.rvalue}. The stderr of slope if {reg.stderr}"
    )
    return reg.slope * expected_lognorm + reg.intercept


def expected_rotation_gain_from_loginf(
    expected_loginf, f_coeffs, g_coeffs, skew, degree_lambda, norm_margin=0.2
):
    d = len(f_coeffs) - 1
    l_tol = expected_loginf + norm_margin

    # incr (cf `auxiliary.c` l 361)
    incr = 0.0

    bounds = []
    for i in range(degree_lambda + 1):
        bounds_i = [-inf, inf]
        for j in range(2):
            # sanity check
            if i + j > d:
                LOGGER.warning(
                    f"Lambda seems to have an anormalously large degree: {degree_lambda} but degree of f is {d}"
                )
                continue
            bounds_i_j = sorted(
                [
                    (-exp(l_tol) / skew ** (i - d / 2) - f_coeffs[i + j]) / g_coeffs[j],
                    (exp(l_tol) / skew ** (i - d / 2) - f_coeffs[i + j]) / g_coeffs[j],
                ]
            )
            if bounds_i_j[0] > bounds_i[0]:
                bounds_i[0] = bounds_i_j[0]
            if bounds_i_j[1] < bounds_i[1]:
                bounds_i[1] = bounds_i_j[1]
        bounds.append(bounds_i)
        if bounds_i[1] - bounds_i[0] > 2.0:
            incr += norm_margin / 2.0

    size_space = prod([kmax - kmin for kmin, kmax in bounds])

    if log(size_space) < 0.999:
        return incr
    return (
        -0.824
        * (
            sqrt(2 * log(size_space))
            - (log(log(size_space) + 1.3766) / (2 * sqrt(2 * log(size_space))))
        )
        + incr
    )


def expected_rotation_gain(
    df, expected_lognorm, f_coeffs, g_coeffs, skew, degree_lambda, norm_margin=0.2
):
    d = len(f_coeffs) - 1
    assert degree_lambda == 1, "Only the case for deg(lambda) == 1 is implemented"
    l_inf = compute_l_inf(df, expected_lognorm, d)
    return expected_rotation_gain_from_loginf(
        l_inf, f_coeffs, g_coeffs, skew, degree_lambda, norm_margin
    )
