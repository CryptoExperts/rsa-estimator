import logging
import pathlib
import re
from math import sqrt

from bin_wrappers import las
from config import load_config_from_cado_parameter_file
from logging_local import create_logger
from parsing_logs.parse_las import plot_relations
from pipeline.config_pipeline import ConfigPipeline
from pipeline.filtering import build_fake_rels, run_merge, run_purge, run_replay
from pipeline.linalg import (
    compute_block_properties,
    generate_random_block,
    read_matrix_properties,
    run_one_iteration_of_krylov_on_one_block,
)
from pipeline.lognorm_estimation import estimate_lognorm
from polynomial import import_from_cado_file

create_logger()
LOGGER_PIPELINE = logging.getLogger("rsa_estimator.pipeline")


def pipeline_digit(num_digits, config):

    ###############Lognorm Estomation#################
    if not config.skip_estimate_lognorm:
        LOGGER_PIPELINE.info("Start of the lognorm estimation phase")
        df, predicted_minimal_lognorm = estimate_lognorm(
            config.num_digits, config.cado_configs, config.n_polyselect_tries
        )
    else:
        LOGGER_PIPELINE.info("Lognorm Estimation has been skipped")

    ############### Compute actual score of the CADO provided polynomial.##########
    LOGGER_PIPELINE.info(
        f"Loading of the Cado polynomial from {config.path_cado_polynomial}"
    )
    poly_cado = import_from_cado_file(config.path_cado_polynomial)
    poly_cado.compute_score()
    with open(config.path_score_poly_cado, "w") as f:
        f.write(poly_cado.stats.to_string())
    LOGGER_PIPELINE.info(
        f"Score of the Cado polynomial stored in {config.path_score_poly_cado}"
    )
    LOGGER_PIPELINE.info(f"Score of the Cado polynomial: {poly_cado.stats.to_string()}")

    ############### Forging of a polynomial##########
    if not config.skip_forging:
        LOGGER_PIPELINE.info("Start of the forging phase")
        # Extract the infos to directly plug into the forge
        n = poly_cado.n
        degree = poly_cado.degree
        g_coeffs = poly_cado.g
        if config.skip_estimate_lognorm:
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

            f_coeffs = [df[f"opt_c{i}"].mean() for i in range(degree + 1)]
            g_coeffs = [df[f"opt_Y{i}"].mean() for i in range(2)]
            alpha = expected_rotation_gain(
                predicted_minimal_lognorm, f_coeffs, g_coeffs, skew
            )

        # make sure that the ad has a reasonable number of small divisors
        num_candidates = forge_one_polynomial(
            n,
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
        )
    else:
        LOGGER_PIPELINE.info("Forging has been skipped")

    if not config.skip_las_cado_poly:
        LOGGER_PIPELINE.info("Sieving the cado polynomial")
        if not config.path_real_relations.exists():
            # run the las pipeline on the CADO polynomial
            run_las(
                config.cado_configs,
                config.path_cado_polynomial,
                config.path_factor_base,
                config.path_real_relations,
                config.n_threads,
                config.n_special_q,
            )
        else:
            LOGGER_PIPELINE.info(
                "Sieving on the Cado polynomial has already been computed. We don't do it again"
            )
    else:
        LOGGER_PIPELINE.info("Sieving on the Cado polynomial has been skipped")
    # "prod" version
    #
    if not config.skip_las_forged_poly:
        LOGGER_PIPELINE.info("Sieving the forged polynomial")
        # Run the las pipeline on the forged polynomial
        las(
            config.cado_configs.config_las.compile_command_makefb(
                config.path_forged_poly, config.path_factor_base
            ),
            config.cado_configs.config_las.compile_command_las(
                config.path_forged_poly,
                config.path_factor_base,
                config.path_forged_relations,
                t=config.n_threads,
                n_sample=config.n_special_q,
            ),
        )

        plot_relations(
            config.path_real_relations,
            config.path_forged_relations,
            config.path_plot_relations,
        )
    else:
        LOGGER_PIPELINE.info("Sieving on the forged polynomial has been skipped")

    # "experimental version"
    if not config.skip_las_candidates:
        LOGGER_PIPELINE.info("Begin to sieve each candidate")
        for i in range(num_candidates):
            LOGGER_PIPELINE.info(f"Sieving candidate{i}")
            path_folder_i = config.path_folder_candidates / f"{i}"
            path_folder_i.mkdir(parents=False, exist_ok=True)
            path_candidate_i = path_folder_i / "forged.poly"
            path_relations_i = path_folder_i / "forged_relation.las"
            path_factor_base_i = path_folder_i / "factor_base.fb1.gz"
            # Run the las pipeline on the forged polynomials
            las(
                config.cado_configs.config_las.compile_command_makefb(
                    path_candidate_i, path_factor_base_i
                ),
                config.cado_configs.config_las.compile_command_las(
                    path_candidate_i,
                    config.path_factor_base,
                    path_relations_i,
                    t=config.n_threads,
                    n_sample=config.n_special_q,
                ),
            )

            path_plot_relations_i = path_folder_i / "compare_las.png"

            plot_relations(
                config.path_real_relations,
                path_relations_i,
                path_plot_relations_i,
            )
    else:
        LOGGER_PIPELINE.info("Sieving on all the candidates has been skipped")

    if not config.skip_filtering:
        # create the fake relations and filter them to create the matrix
        nrels = build_fake_rels(config)

        LOGGER_PIPELINE.info(f"{nrels} fake relations have been created")

        run_purge(config, nrels)

        LOGGER_PIPELINE.info("Purge done")

        run_merge(config)

        LOGGER_PIPELINE.info("Merge done")

        run_replay(config)

        LOGGER_PIPELINE.info("Replay done")
    else:
        LOGGER_PIPELINE.info("Filtering has been skipped")

    if not config.skip_linalg:
        shape, density = read_matrix_properties(config)
        LOGGER_PIPELINE.info(f"The matrix has shape {shape} and density {density}")

        shape_block, density_block = compute_block_properties(config, shape, density)
        LOGGER_PIPELINE.info(
            f"A block has shape {shape_block} with density {density_block}"
        )

        generate_random_block(config, shape_block, density_block)
        LOGGER_PIPELINE.info(
            f"A random block has been generated at {config.path_random_matrix}"
        )

        LOGGER_PIPELINE.info("Running one Krylov iteration on the random block.")
        run_one_iteration_of_krylov_on_one_block(config)
        LOGGER_PIPELINE.info("Krylov done !")


def full_pipeline():
    ROOT_WORKDIRS = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/pipeline/data"
    )

    PATH_CADO = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/inria_kleptomaniak_cado_nfs/"
    )

    PATH_CONFIG_PIPELINE = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/pipeline/pipeline_config.json5"
    )
    pattern = re.compile(r"c(\d+)\.poly$")

    digits = []
    for file in (PATH_CADO / "parameters" / "polynomials").iterdir():
        if file.is_file():
            match = pattern.match(file.name)
            if match:
                num_digits = int(match.group(1))
                digits.append(num_digits)

    for num_digits in sorted(digits):
        if num_digits >= 150 and num_digits <= 170:
            LOGGER_PIPELINE.info(f"Running Pipeline for size: {num_digits} digits")

            config = ConfigPipeline.load_from_file(PATH_CONFIG_PIPELINE)
            config.num_digits = num_digits

            path_cado_config_file = (
                PATH_CADO / f"parameters/factor/params.c{num_digits}"
            )

            LOGGER_PIPELINE.info(
                f"Loading of the config for cado for {num_digits} in {path_cado_config_file}"
            )
            config.cado_configs = load_config_from_cado_parameter_file(
                path_cado_config_file
            )
            config.set_workdir(ROOT_WORKDIRS / f"{num_digits}")
            config.set_path_cado(PATH_CADO)
            config.path_cado_polynomial = (
                PATH_CADO / "parameters" / "polynomials" / f"c{num_digits}.poly"
            )

            pipeline_digit(num_digits, config)


if __name__ == "__main__":
    full_pipeline()


# if __name__ == "__main__":
#     ROOT_WORKDIRS = pathlib.Path(
#         "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/pipeline/data"
#     )

#     PATH_CADO = pathlib.Path(
#         "/home/nicolas/kleptomaniak/inria_kleptomaniac/inria_kleptomaniak_cado_nfs/"
#     )

#     PATH_CONFIG_PIPELINE = pathlib.Path(
#         "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/pipeline/pipeline_config.json5"
#     )

#     config = ConfigPipeline.load_from_file(PATH_CONFIG_PIPELINE)

#     num_digits = 135
#     config.num_digits = num_digits

#     path_cado_config_file = PATH_CADO / f"parameters/factor/params.c{num_digits}"

#     LOGGER_PIPELINE.info(
#         f"Loading of the config for cado for {num_digits} in {path_cado_config_file}"
#     )
#     config.cado_configs = load_config_from_cado_parameter_file(path_cado_config_file)
#     config.set_workdir(ROOT_WORKDIRS / f"{num_digits}")
#     config.set_path_cado(PATH_CADO)
#     config.path_cado_polynomial = (
#         PATH_CADO / "parameters" / "polynomials" / f"c{num_digits}.poly"
#     )

#     run_one_iteration_of_krylov(config)
