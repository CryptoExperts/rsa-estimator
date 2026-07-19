import sys
import logging
import os
import pathlib
import re

from rsa_estimator.config import load_config_from_cado_parameter_file
from rsa_estimator.logging import configure_logging
from rsa_estimator.parsing.parse_las import plot_relations
from rsa_estimator.polynomial import import_from_cado_file
from rsa_estimator.pipeline.forging import forge_one_polynomial
from rsa_estimator.pipeline.rotation_gain import expected_rotation_gain, estimate_skewness, get_average_coeffs

from .config_pipeline import ConfigPipeline
from .filtering import build_fake_rels, run_merge, run_purge, run_replay
from .las import run_las, parse_and_export_results_las
from .linalg import (
    compute_block_properties,
    generate_random_block,
    read_matrix_properties,
    run_one_iteration_of_krylov_on_one_block,
)
from .lognorm_estimation import estimate_lognorm, reduced_polyselect

LOGGER = logging.getLogger(__name__)


def pipeline_digit(config):
    # Reduced Polyselect Run
    if not config.skip_reduced_polyselect_run:
        LOGGER.info("Start of the reduced polyselect run")
        df, increased_incr, original_incr = reduced_polyselect(config.num_digits, config.cado_configs, config.n_polyselect_tries)
    else:
        LOGGER.info("Reduced Polyselect has been skipped")


    ###############Lognorm Estimation#################
    if not config.skip_estimate_lognorm:
        LOGGER.info("Start of the lognorm estimation phase")
        df, predicted_minimal_lognorm = estimate_lognorm(
             df, increased_incr, original_incr
        )
    else:
        LOGGER.info("Lognorm Estimation has been skipped")

    ############### Compute actual score of the CADO provided polynomial.##########
    LOGGER.info(f"Loading of the Cado polynomial from {config.path_cado_polynomial}")
    poly_cado = import_from_cado_file(config.path_cado_polynomial)
    poly_cado.compute_score()
    with open(config.path_score_poly_cado, "w") as f:
        f.write(poly_cado.stats.to_string())
    LOGGER.info(f"Score of the Cado polynomial stored in {config.path_score_poly_cado}")
    LOGGER.info(f"Score of the Cado polynomial: {poly_cado.stats.to_string()}")

    ############### Forging of a polynomial##########
    if not config.skip_forging:
        LOGGER.info("Start of the forging phase")
        # Extract the infos to directly plug into the forge
        n = poly_cado.n
        degree = poly_cado.degree
        if config.skip_estimate_lognorm:
            # if we did not estimate the lognorm, we just take the cado poly has a reference
            f_coeffs = poly_cado.f
            alpha = poly_cado.stats.alpha
            skew = poly_cado.skew
        else:
            # estimate skewness and expected rotation gain
            skew = estimate_skewness(df, degree)
            f_coeffs, g_coeffs = get_average_coeffs(df, degree)
            alpha = expected_rotation_gain(
                predicted_minimal_lognorm, f_coeffs, g_coeffs, skew, degree_lambda=config.degree_lambda, norm_margin=config.norm_margin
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
            config.bound_p_alpha,
            config.bound_divisors_resultant
        )
    else:
        LOGGER.info("Forging has been skipped")

    if not config.skip_las_cado_poly:
        LOGGER.info("Sieving the cado polynomial")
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
            parse_and_export_results_las(config.path_real_relations, config.path_parsed_results_real_relations)
        else:
            LOGGER.info(
                "Sieving on the Cado polynomial has already been computed. We don't do it again"
            )
    else:
        LOGGER.info("Sieving on the Cado polynomial has been skipped")
    # "prod" version
    #
    if not config.skip_las_forged_poly:
        LOGGER.info("Sieving the forged polynomial")
        # Run the las pipeline on the forged polynomial
        run_las(
            config.cado_configs,
            config.path_forged_poly,
            config.path_factor_base,
            config.path_forged_relations,
            config.n_threads,
            config.n_special_q,
        )

        parse_and_export_results_las(config.path_forged_relations, config.path_parsed_results_forged_relations)

        plot_relations(
            config.path_real_relations,
            config.path_forged_relations,
            config.path_plot_relations,
        )
    else:
        LOGGER.info("Sieving on the forged polynomial has been skipped")

    if not config.skip_las_candidates:
        LOGGER.info("Begin to sieve each candidate")
        for i in range(num_candidates):
            LOGGER.info(f"Sieving candidate{i}")
            path_folder_i = config.path_folder_candidates / f"{i}"
            path_folder_i.mkdir(parents=False, exist_ok=True)
            path_candidate_i = path_folder_i / "forged.poly"
            path_relations_i = path_folder_i / "forged_relation.las"
            path_factor_base_i = path_folder_i / "factor_base.fb1.gz"
            # Run the las pipeline on the forged polynomials
            run_las(
                config.cado_configs,
                path_candidate_i,
                path_factor_base_i,
                path_relations_i,
                config.n_threads,
                config.n_special_q
            )

            path_parsed_results_i = path_factor_base_i = path_folder_i / "results_las.json"
            parse_and_export_results_las(path_relations_i, path_parsed_results_i)

            path_plot_relations_i = path_folder_i / "compare_las.png"

            plot_relations(
                config.path_real_relations,
                path_relations_i,
                path_plot_relations_i,
            )
    else:
        LOGGER.info("Sieving on all the candidates has been skipped")

    if not config.skip_filtering:
        # create the fake relations and filter them to create the matrix
        nrels = build_fake_rels(config)

        LOGGER.info(f"{nrels} fake relations have been created")

        run_purge(config, nrels)

        LOGGER.info("Purge done")

        run_merge(config)

        LOGGER.info("Merge done")

        run_replay(config)

        LOGGER.info("Replay done")
    else:
        LOGGER.info("Filtering has been skipped")

    if not config.skip_linalg:
        shape, density = read_matrix_properties(config)
        LOGGER.info(f"The matrix has shape {shape} and density {density}")

        shape_block, density_block = compute_block_properties(config, shape, density)
        LOGGER.info(f"A block has shape {shape_block} with density {density_block}")

        generate_random_block(config, shape_block, density_block)
        LOGGER.info(f"A random block has been generated at {config.path_random_matrix}")

        LOGGER.info("Running one Krylov iteration on the random block.")
        run_one_iteration_of_krylov_on_one_block(config)
        LOGGER.info("Krylov done !")



def setup_pipeline(num_digits, path_workdir_root_override=None):
    # Lookup the pipeline config
    try:
        path_config_pipeline = os.environ["PATH_CONFIG_PIPELINE"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_CONFIG_PIPELINE is not set")

    path_config_pipeline = pathlib.Path(path_config_pipeline)
    if not path_config_pipeline.exists():
        raise FileNotFoundError(f"File {path_config_pipeline} (set in PATH_CONFIG_PIPELINE) does not exists")
    config = ConfigPipeline.load_from_file(path_config_pipeline)

    config.num_digits = num_digits

    # Set the path to the cado installation
    try:
        path_cado = os.environ["CADO_BUILD_DIR"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_CONFIG_PIPELINE is not set")
    path_cado_build = pathlib.Path(path_cado)
    if not path_cado_build.exists():
        raise FileNotFoundError(f"Folder {path_cado_build} (set in CADO_BUILD_DIR) does not exists")
    config.set_path_cado(path_cado_build)


    # Load the cado config for this modulus size
    path_cado_config_file = (
        path_cado_build.parent / f"parameters/factor/params.c{num_digits}"
    )
    LOGGER.info(
        f"Loading of the config for cado for {num_digits} in {path_cado_config_file}"
    )
    if not path_cado_config_file.exists():
        raise FileNotFoundError(f"File {path_cado_config_file} (set with CADO_BUILD_DIR) does not exists")
    setattr(config, "cado_configs",load_config_from_cado_parameter_file(
        path_cado_config_file
    ))


    if path_workdir_root_override is None:
        # Set the wordir for this run. Append the num digits
        try:
            path_workdir_root = os.environ["PATH_WORKDIR_PIPELINE"]
        except KeyError:
            raise EnvironmentError("Environment Variable PATH_WORKDIR is not set")
    else:
        path_workdir_root = path_workdir_root_override
    path_workdir_root = pathlib.Path(path_workdir_root)
    path_workdir = path_workdir_root / f"{num_digits}"
    path_workdir.mkdir(parents=True, exist_ok=True)
    config.set_workdir(path_workdir)


    # Set the path of the reference polynomial from cado (useful if we do some comparisons)
    path_cado_polynomial = path_cado_build.parent / "parameters" / "polynomials" / f"c{num_digits}.poly"
    if not path_cado_polynomial.exists():
        raise FileNotFoundError(f"The polynomial at {path_cado_polynomial} does not exists")

    setattr(config, "path_cado_polynomial", path_cado_polynomial)

    # Set the path to save the figures
    path_figures = path_workdir_root.parent / "figures"
    path_figures.mkdir(exist_ok=True)
    setattr(config, "path_figures", path_figures)


    # serialize the config object in the workdir
    config.serialize(path_workdir)
    return config



def runner_setup():
    setup_pipeline(int(sys.argv[1]))



def full_pipeline():
    PATH_CADO = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/inria_kleptomaniak_cado_nfs/"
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
            LOGGER.info(f"Running Pipeline for size: {num_digits} digits")
            config = setup_pipeline(num_digits)

            pipeline_digit(config)


def main():
    configure_logging()
    full_pipeline()


# if __name__ == "__main__":
#     configure_logging()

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
