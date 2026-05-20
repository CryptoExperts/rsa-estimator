import logging
import pathlib
import re
from math import sqrt

from bin_wrappers import las
from config import load_config_from_cado_parameter_file
from logging_local import create_logger
from parsing_logs.parse_las import plot_relations
from pipeline.forging import forge_one_polynomial
from pipeline.las import run_las
from pipeline.linalg import build_fake_rels, run_merge, run_purge
from pipeline.lognorm_estimation import estimate_lognorm
from polynomial import import_from_cado_file

N_POLYSELECT_TRIES = 100
N_THREADS = 150
N_SAMPLES_LAS = N_THREADS * 3

SKIP_ESTIMATE_LOGNORM = True
SKIP_FORGING = True
SKIP_LAS_CADO_POLY = True
SKIP_LAS_FORGED_POLY = True
SKIP_LAS_CANDIDATES = True

create_logger()

LOGGER_PIPELINE = logging.getLogger("rsa_estimator.pipeline")


def pipeline_digit(num_digits):
    ##############Setting various parameters##################
    PATH_PARAMETERS_CADO = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/inria_kleptomaniak_cado_nfs/parameters/"
    )
    PATH_POLYNOMIALS_CADO = PATH_PARAMETERS_CADO / "polynomials"

    PATH_PIPELINE = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/pipeline/"
    )
    PATH_DATA_PIPELINE = PATH_PIPELINE / "data" / f"{num_digits}"
    PATH_DATA_PIPELINE.mkdir(parents=True, exist_ok=True)
    FORGED_POLY_FILENAME = "forged.poly"
    FORGED_RELATIONS_FILENAME = "forged_relations.las"
    PLOT_RELATIONS_FILENAME = "compare_las.png"

    path_cado_config_file = PATH_PARAMETERS_CADO / f"factor/params.c{num_digits}"

    path_factor_base = PATH_DATA_PIPELINE / "factor_base.fb1.gz"
    path_output_las_real_relations = PATH_DATA_PIPELINE / "real_relations.las"

    path_cado_polynomial = PATH_POLYNOMIALS_CADO / f"c{num_digits}.poly"

    N_PATHS = 1

    # Load the config of cado for this size of modulus
    configs_holder = load_config_from_cado_parameter_file(path_cado_config_file)

    # Set the multithreading
    configs_holder.config_polyselect.__setattr__("t", N_THREADS)

    ###############Lognorm Estomation#################
    if not SKIP_ESTIMATE_LOGNORM:
        df, predicted_minimal_lognorm = estimate_lognorm(
            num_digits, configs_holder, N_POLYSELECT_TRIES
        )
    else:
        LOGGER_PIPELINE.info("Lognorm Estimation has been skipped")

    ############### Compute actual score of the CADO provided polynomial.##########
    poly_cado = import_from_cado_file(path_cado_polynomial)
    poly_cado.compute_score()

    path_score_poly_cado = PATH_DATA_PIPELINE / "cado_polynomial.score"
    with open(path_score_poly_cado, "w") as f:
        f.write(poly_cado.stats.to_string())
    LOGGER_PIPELINE.info(
        f"Score of the Cado polynomial stored in {path_score_poly_cado}"
    )
    LOGGER_PIPELINE.info(f"Score of the Cado polynomial: {poly_cado.stats.to_string()}")

    ############### Forging of a polynomial##########
    if not SKIP_FORGING:
        # Extract the infos to directly plug into the forge
        n = poly_cado.n
        degree = poly_cado.degree
        g_coeffs = poly_cado.g
        if SKIP_ESTIMATE_LOGNORM:
            # if we did not estimate the lognorm, we just take the cado poly has a reference
            f_coeffs = poly_cado.f
            alpha = poly_cado.stats.alpha
            skew = poly_cado.skew
        else:
            # estimate skewness and expected rotation gain
            ad_mean = df[f"opt_c{degree}"].mean()
            ad_minus_one_mean = df[f"opt_c{degree - 1}"].mean()
            ad_minus_two_mean = df[f"opt_c{degree - 2}"].mean()
            skew = max(sqrt(ad_minus_two_mean / ad_mean), (ad_minus_one_mean / ad_mean))

            alpha = expected_rotation_gain(predicted_minimal_lognorm)
            f_coeffs = [df[f"opt_c{i}"].mean() for i in range(degree + 1)]

        # make sure that the ad has a reasonable number of small divisors
        PROJECTIVE_PRIMES = [2, 3, 5, 7]

        num_candidates = forge_one_polynomial(
            n,
            degree,
            alpha,
            skew,
            f_coeffs,
            g_coeffs,
            PROJECTIVE_PRIMES,
            PATH_DATA_PIPELINE,
            FORGED_POLY_FILENAME,
            N_PATHS,
        )
    else:
        LOGGER_PIPELINE.info("Forging has been skipped")

    if not SKIP_LAS_CADO_POLY:
        # run the las pipeline on the CADO polynomial
        run_las(
            configs_holder,
            path_cado_polynomial,
            path_factor_base,
            path_output_las_real_relations,
            N_THREADS,
            N_SAMPLES_LAS,
        )
    else:
        LOGGER_PIPELINE.info("Sieving on the Cado polynomial has been skipped")

    # "prod" version
    path_forged_poly = PATH_DATA_PIPELINE / FORGED_POLY_FILENAME
    path_output_las_forged_relations = PATH_DATA_PIPELINE / FORGED_RELATIONS_FILENAME
    if not SKIP_LAS_FORGED_POLY:
        # Run the las pipeline on the forged polynomial
        las(
            configs_holder.config_las.compile_command_makefb(
                path_forged_poly, path_factor_base
            ),
            configs_holder.config_las.compile_command_las(
                path_forged_poly,
                path_factor_base,
                path_output_las_forged_relations,
                t=N_THREADS,
                n_sample=N_THREADS,
            ),
        )

        path_plot_relations = PATH_DATA_PIPELINE / PLOT_RELATIONS_FILENAME

        plot_relations(
            path_output_las_real_relations,
            path_output_las_forged_relations,
            path_plot_relations,
        )
    else:
        LOGGER_PIPELINE.info("Sieving on the forged polynomial has been skipped")

    # "experimental version"
    if not SKIP_LAS_CANDIDATES:
        for i in range(num_candidates):
            path_forged_i = PATH_DATA_PIPELINE / f"candidate_{i}"
            path_output_las_forged_relations_i = (
                PATH_DATA_PIPELINE / f"forged_relation_candidate{i}"
            )
            # Run the las pipeline on the forged polynomials
            las(
                configs_holder.config_las.compile_command_makefb(
                    path_forged_i, path_factor_base
                ),
                configs_holder.config_las.compile_command_las(
                    path_forged_i,
                    path_factor_base,
                    path_output_las_forged_relations_i,
                    t=N_THREADS,
                    n_sample=N_THREADS,
                ),
            )

            path_plot_relations = PATH_DATA_PIPELINE / f"compare_las_candidate{i}"

            plot_relations(
                path_output_las_real_relations,
                path_output_las_forged_relations_i,
                path_plot_relations,
            )
    else:
        LOGGER_PIPELINE.info("Sieving on all the candidates has been skipped")

    ########### WIP ###########
    SHRINK_FACTOR = 1  # 1 in `estimate_matsize.sh` (thanks)
    KEEP_PURGE = 3  # 3 dans `estimate_matsize.sh`
    VALUE_SKIP_MERGE = 32  # 32 dans `estimate_matsize.sh\

    # create the fake relations and filter them to create the matrix
    path_renumber_file = PATH_DATA_PIPELINE / "renumber_forged"
    path_purged_file = PATH_DATA_PIPELINE / "purged_forged.gz"
    path_log_purge = PATH_DATA_PIPELINE / "purge.log"
    path_merged_file = PATH_DATA_PIPELINE / "history.gz"

    nrels = build_fake_rels(
        configs_holder,
        path_forged_poly,
        path_renumber_file,
        path_output_las_forged_relations,
        N_THREADS,
        SHRINK_FACTOR,
    )
    LOGGER_PIPELINE.info(f"{nrels} fake relations have been created")

    run_purge(
        configs_holder.config_filter,
        path_purged_file,
        path_output_las_forged_relations,
        path_log_purge,
        nrels,
        KEEP_PURGE,
        N_THREADS,
        SHRINK_FACTOR,
    )

    run_merge(
        configs_holder.config_filter,
        path_merged_file,
        path_purged_file,
        VALUE_SKIP_MERGE,
        N_THREADS,
    )


def full_pipeline():
    PATH_PARAMETERS_CADO = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/inria_kleptomaniak_cado_nfs/parameters/"
    )
    PATH_POLYNOMIALS_CADO = PATH_PARAMETERS_CADO / "polynomials"
    pattern = re.compile(r"c(\d+)\.poly$")

    digits = []
    for file in PATH_POLYNOMIALS_CADO.iterdir():
        if file.is_file():
            match = pattern.match(file.name)
            if match:
                num_digits = int(match.group(1))
                digits.append(num_digits)

    for num_digits in sorted(digits):
        if num_digits in [120]:
            LOGGER_PIPELINE.info(f"Running Pipeline for {num_digits}")
            pipeline_digit(num_digits)


if __name__ == "__main__":
    full_pipeline()
