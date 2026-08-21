import json
import logging
from math import exp, inf, log, prod, sqrt
import pandas as pd

from scipy.stats import linregress

from rsa_estimator.parsing.parse_polyselect import load_csv_polyselect
from rsa_estimator.pipeline.manifest import update_manifest
from rsa_estimator.polynomial_generation.tree import projective_alpha

from .config_pipeline import load_config_for_runners

LOGGER = logging.getLogger(__name__)


def get_average_coeffs(df, degree):
    f_coeffs_avg = [int(df[f"opt_c{i}"].apply(abs).mean()) for i in range(degree+1)]
    g_coeffs_avg = [int(df[f"opt_Y{i}"].apply(abs).mean()) for i in range(2)]
    return f_coeffs_avg, g_coeffs_avg

def get_min_coeffs(df, degree):
    f_coeffs_avg = [int(df[f"opt_c{i}"].apply(abs).min()) for i in range(degree+1)]
    g_coeffs_avg = [int(df[f"opt_Y{i}"].apply(abs).min()) for i in range(2)]
    return f_coeffs_avg, g_coeffs_avg



def get_quantile_coeffs(df, degree, quantile):
    f_coeffs_avg = [int(df[f"opt_c{i}"].apply(abs).quantile(quantile)) for i in range(degree+1)]
    g_coeffs_avg = [int(df[f"opt_Y{i}"].apply(abs).quantile(quantile)) for i in range(2)]
    return f_coeffs_avg, g_coeffs_avg



def estimate_skewness(df, degree):
    ad_mean = df[f"opt_c{degree}"].apply(abs).mean()
    ad_minus_one_mean = df[f"opt_c{degree-1}"].apply(abs).mean()

    col = df[f"opt_c{degree-2}"]
    numeric = pd.to_numeric(col, errors="coerce")
    print(col[numeric.isna() & col.notna()])

    ad_minus_two_mean = df[f"opt_c{degree-2}"].apply(abs).mean()
    return max(sqrt(ad_minus_two_mean / ad_mean), (ad_minus_one_mean / ad_mean))


# Is this skewness function better
# def estimate_skewness(df, degree, lognorm):
#     assert degree == 5, "Only degree 5 is implemented"
#     ad_minus_two_mean = df[f"opt_c{degree-2}"].apply(abs).min()
#     skew = 1536 / (7 * pi) * exp(2 * lognorm) / int(ad_minus_two_mean)**2
#     assert skew > 0, f"1536 / (7 * pi) * exp(2 * {lognorm}) / {ad_minus_two_mean}**2={skew}"
#     return skew


def compute_projective_alpha(df, degree):
    return df.apply(lambda row: compute_projective_alpha(row, degree), axis=1)

def compute_l_inf(df, degree):
    coeff_cols = [f"opt_c{i}" for i in range(degree + 1)]

    # Filter the degenerate cases
    bad_rows = df[
        (df["opt_skew"] <= 0)
        | df[coeff_cols].eq(0).any(axis=1)
    ]

    LOGGER.warning(f"Removed {len(bad_rows)} from the dataset that would break the loginf computation")
    df = df.drop(index=bad_rows.index)

    df["opt_loginf"] = df.apply(
        lambda row: max(
            log(abs(row[c]) * row["opt_skew"] ** (i - degree / 2))
            for i, c in enumerate(coeff_cols)
        ),
        axis=1,
    )
    return df


def predict_l_inf(df, expected_lognorm, degree):
    # compute a regression between lognorm and loginf to get a rough constant between both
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
            bounds_i[0] = max(bounds_i[0], bounds_i_j[0])
            bounds_i[1] = min(bounds_i[1], bounds_i_j[1])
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
    df = compute_l_inf(df, d)
    l_inf = predict_l_inf(df, expected_lognorm, d)
    return expected_rotation_gain_from_loginf(
        l_inf, f_coeffs, g_coeffs, skew, degree_lambda, norm_margin
    )


def runner_alpha_estimation(num_digits=None, path_workdir_root=None):
    config = load_config_for_runners(num_digits, path_workdir_root)

    LOGGER.info(f"Running alpha estimation for num_digits={num_digits}")

    # load the data generated by Polyselect
    df = load_csv_polyselect(config.path_polyselect_csv)

    # load the expected lognorm computed by the previous phase
    with open(config.path_estimation_lognorm, "r") as f:
        estimations = json.load(f)
        expected_lognorm = estimations["estimation_lognorm"]

    # compute the necessary metrics for the prediction
    degree = config.cado_configs.config_polyselect.degree
    skew = estimate_skewness(df, degree)
    f_coeffs, g_coeffs = get_average_coeffs(df, degree)

    rotation_gain = expected_rotation_gain(
        df,
        expected_lognorm,
        f_coeffs,
        g_coeffs,
        skew,
        config.degree_lambda,
        config.norm_margin
    )

    product_projective_primes = prod(config.projective_primes)
    head_coeff =  (
        round(f_coeffs[-1] / product_projective_primes) * product_projective_primes
    )
    computed_proj_alpha = projective_alpha(head_coeff)
    estimation_alpha = computed_proj_alpha + rotation_gain
    with open(config.path_estimation_alpha, "w") as f:
        json.dump({
            "estimation_alpha": estimation_alpha
        }, f)

    update_manifest(config, "estimation", files = [config.path_estimation_alpha])
