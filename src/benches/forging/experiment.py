import logging
import pathlib
import pickle

import galois
import pandas as pd

from benches.utils import iter_on_cado_polynomials, load_config_from_env_and_num_digits
from rsa_estimator.logging import configure_logging
from rsa_estimator.parsing.parse_las import parse_log_las
from rsa_estimator.pipeline.forging import forge_one_polynomial
from rsa_estimator.pipeline.las import run_las_on_block
from rsa_estimator.polynomial import import_from_cado_file

configure_logging(console=False, socket=True)
LOGGER = logging.getLogger(__name__)

def create_config(num_digits):
    path_workdir = pathlib.Path(__file__).parent / "data"
    path_workdir.mkdir(exist_ok=True)
    config =  load_config_from_env_and_num_digits(num_digits, path_workdir)
    return config



def datapoint_forge(config):
    # Retrieve the cado poly for this size and write its score
    poly_cado = import_from_cado_file(config.path_cado_polynomial)
    poly_cado.compute_score()
    with open(config.path_score_poly_cado, "w") as f:
        f.write(poly_cado.stats.to_string())

    degree = poly_cado.degree
    g_coeffs = poly_cado.g
    f_coeffs = poly_cado.f
    alpha = poly_cado.stats.alpha
    skew = poly_cado.skew

    num_candidates = forge_one_polynomial(
        degree,
        alpha,
        skew,
        f_coeffs,
        g_coeffs,
        config.projective_primes,
        config.path_forged_poly,
        config.path_folder_candidates,
        config.n_paths,
        config.alpha_tolerance,
        config.bound_p_alpha,
        config.bound_divisors_resultant
    )

    assert num_candidates > 0
    return num_candidates


def runner_forge(bounds):
    counters = {}
    for num_digits, _ in iter_on_cado_polynomials(bounds):
        LOGGER.info(f"Running experiment `forging` for size {num_digits}")
        config = create_config(num_digits)
        num_candidates = datapoint_forge(config)
        counters[num_digits] = num_candidates
    # save the counters
    with open(pathlib.Path(__file__).parent / "data" / "counters_candidates.pickle", "wb") as f:
        pickle.dump(counters, f)



def load_datapoint(config, num_candidates):
    polynomials = [import_from_cado_file(config.path_folder_candidates / f"{i}" / "forged.poly") for i in range(num_candidates)]
    for p in polynomials:
        p.compute_score()



    data_polynomials = []
    for i in range(num_candidates):
        data_polynomials.append([polynomials[i].stats.lognorm, polynomials[i].stats.alpha, polynomials[i].stats.MurphyE, polynomials[i].compute_resultant()])

    df = pd.DataFrame.from_records(data_polynomials, columns=["lognorm", "alpha", "MurphyE", 'resultant'])

    def smallest_divisor(x):
        factors, _, cofactor = galois.trial_division(x, B=1000)
        if factors:
            return factors[0]
        else:
            return cofactor

    df["divisor_resultant"] = df["resultant"].apply(lambda x : smallest_divisor(x))


    path_cado_polynomial = config.path_cado_polynomial
    cado_polynomial = import_from_cado_file(path_cado_polynomial)
    cado_polynomial.compute_score()

    target = {
        "lognorm":[cado_polynomial.stats.lognorm],
        "alpha" : [cado_polynomial.stats.alpha],
        "MurphyE": [cado_polynomial.stats.MurphyE],   # packing values in lists is useful for later conversion to DataFrames
    }

    return df, target


def load_data_forging(bounds):
    """
    Returns two dataframes:
        - One contains the data about the candidates that have been generated. It has a layer of indexation corresponding to num_digits
        - The other one contains data about cado polys. This one has only one index, which match the num_digits.
    """
    # retrieve the counters
    with open(pathlib.Path(__file__).parent / "data" / "counters_candidates.pickle", "rb") as f:
        counters = pickle.load(f)

    digits = []
    frames = []
    targets = []
    for num_digits, _ in iter_on_cado_polynomials(bounds):
        config = create_config(num_digits)
        num_candidates = counters[num_digits]
        df, target = load_datapoint(config, num_candidates)
        frames.append(df)
        targets.append(target)
        digits.append(num_digits)

    df = pd.concat(frames, keys=digits)
    all_targets_df = [pd.DataFrame.from_dict(target) for target in targets]
    target_df = pd.concat(all_targets_df, keys=digits, names=["num_digits"], ignore_index=False)
    target_df.reset_index(level=1, drop=True, inplace=True)

    return df, target_df



def run_las_on_cado_file(config):
    run_las_on_block(
        config.cado_configs,
        config.path_cado_polynomial,
        config.path_factor_base,
        config.path_real_relations,
        q0=config.cado_configs.config_las.qmin,
        q1=2*config.cado_configs.config_las.qmin,
        t=config.n_threads,
        n_samples=config.n_special_q,
    )


def run_las_on_forged_poly(config):
    run_las_on_block(
        config.cado_configs,
        config.path_forged_poly,
        config.path_factor_base,
        config.path_forged_relations,
        q0=config.cado_configs.config_las.qmin,
        q1=2*config.cado_configs.config_las.qmin,
        t=config.n_threads,
        n_samples=config.n_special_q,
    )


def run_las_on_candidate_i(config, i_candidate):
    # check whether the candidate exists
    path_candidate = config.path_folder_candidates / f"{i_candidate}" / "forged.poly"
    assert path_candidate.exists()
    path_relations = config.path_folder_candidates / f"{i_candidate}" / "forged_relations.las"
    path_factor_base = config.path_folder_candidates / f"{i_candidate}" / "factor_base.fb1.gz"
    run_las_on_block(
        config.cado_configs,
        path_candidate,
        path_factor_base,
        path_relations,
        q0=config.cado_configs.config_las.qmin,
        q1=2*config.cado_configs.config_las.qmin,
        t=config.n_threads,
        n_samples=config.n_special_q,
    )


def runner_las_on_size(config, with_cado_poly=True, with_forged_poly=True, with_candidates=True, max_candidates=None):
    if with_cado_poly:
        run_las_on_cado_file(config)
    if with_forged_poly:
        run_las_on_forged_poly(config)
    if with_candidates:
        assert max_candidates is not None, "The argument max_candidate should be set."
        for i in range(max_candidates):
            run_las_on_candidate_i(config, i)


def runner_las(bounds, with_cado_poly=True, with_forged_poly=True, with_candidates=True, max_candidates=None):
    for num_digits, _ in iter_on_cado_polynomials(bounds):
        config = create_config(num_digits)
        runner_las_on_size(config, with_cado_poly, with_forged_poly, with_candidates, max_candidates)



def load_stats_las_config(config, with_cado_poly=True, with_forged_poly=True, with_candidates=True, max_candidates=None):
    if with_cado_poly:
        data_cado = (
            pd.DataFrame.from_dict(parse_log_las(config.path_real_relations)[0])
            .sort_values("special_q")
            .reset_index(drop=True)
        )
    else:
        data_cado = None

    if with_forged_poly:
        data_forged = (
            pd.DataFrame.from_dict(parse_log_las(config.path_forged_relations)[0])
            .sort_values("special_q")
            .reset_index(drop=True)
        )
    else:
        data_forged = None
    if with_candidates:
        assert max_candidates is not None, "The argument max_candidate should be set."
        data_candidates = [
            pd.DataFrame.from_dict(parse_log_las(config.path_folder_candidates / f"{i}" / "forged_relations.las")[0])
            .sort_values("special_q")
            .reset_index(drop=True)
            for i in range(max_candidates)
        ]

        data_candidates_merged = pd.concat(data_candidates, keys=[f"candidate_{i}" for i in range(max_candidates)])
    else:
        data_candidates = None

    return data_cado, data_forged, data_candidates_merged


def load_stats_las(bounds, with_cado_poly=True, with_forged_poly=True, with_candidates=True, max_candidates=None):
    all_data_cado, all_data_forged, all_data_candidates = [], [], []
    all_digits = [n for n, _ in iter_on_cado_polynomials(bounds)]
    for num_digits in all_digits:
        config = create_config(num_digits)
        data_cado, data_forged, data_candidates_merged = load_stats_las_config(config, with_cado_poly, with_forged_poly, with_candidates, max_candidates)
        all_data_cado.append(data_cado)
        all_data_forged.append(data_forged)
        all_data_candidates.append(data_candidates_merged)


    if all_data_cado:
        all_data_cado = pd.concat(all_data_cado, keys=all_digits)
    else:
        all_data_cado = None

    if all_data_forged:
        all_data_forged = pd.concat(all_data_forged, keys=all_digits)
    else:
        all_data_forged = None

    if all_data_candidates:
        all_data_candidates = pd.concat(all_data_candidates, keys=all_digits)
    else:
        all_data_candidates = None

    return all_data_cado, all_data_forged, all_data_candidates



def runner(bounds, with_cado_poly=True, with_forged_poly=True, with_candidates=True, max_candidates=None):
    runner_forge(bounds)
    df, target_df = load_data_forging(bounds)
    runner_las(bounds, with_cado_poly, with_forged_poly, with_candidates, max_candidates)
    return df, target_df


if __name__ == "__main__":
    runner_las((156, 165), max_candidates=10)
