import json
import pathlib
import re
import subprocess
import sys
from math import gcd, log

from bin_wrappers import las, polyselect
from config import load_config_from_cado_parameter_file
from experiment import create_random_rsa_modulus
from parsing_logs.parse_las import parse_log_las, plot_relations
from polynomial import import_from_cado_file

N_POLYSELECT_TRIES = 100
N_THREADS = 150

SKIP_ESTIMATE_LOGNORM = True
SKIP_FORGING = False
SKIP_LAS = False
SKIP_LAS_CADO_POLY = False


def compute_realistic_incr(config_polyselect):
    admax = config_polyselect.admax
    admin = config_polyselect.admin
    incr = config_polyselect.incr
    n_tries = (admax - admin) // incr

    if n_tries < N_POLYSELECT_TRIES:
        return n_tries
    else:
        ratio = n_tries // N_POLYSELECT_TRIES
    return incr, incr * round(ratio)


def call_sage(function_name: str, *args):
    path_sage_bridge = (
        pathlib.Path(__file__).parent / "../polynomial_generation/sage_bridge.py"
    ).resolve()

    payload = {
        "function": function_name,
        "args": args,
    }

    try:
        _ = subprocess.run(
            ["sage", "-python", str(path_sage_bridge), json.dumps(payload)],
            check=True,
            capture_output=False,
            text=True,
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Sage call failed\n"
            f"Command: {e.cmd}\n"
            f"Return code: {e.returncode}\n"
            f"STDOUT:\n{e.stdout}\n"
            f"STDERR:\n{e.stderr}"
        ) from e


def pipeline_digit(num_digits):
    PATH_PARAMETERS_CADO = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/inria_kleptomaniak_cado_nfs/parameters/"
    )
    PATH_POLYNOMIALS_CADO = PATH_PARAMETERS_CADO / "polynomials"

    PATH_PIPELINE = pathlib.Path(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/pipeline/"
    )
    PATH_DATA_PIPELINE = PATH_PIPELINE / "data" / f"{num_digits}"
    PATH_DATA_PIPELINE.mkdir(exist_ok=True)

    path_cado_config_file = PATH_PARAMETERS_CADO / f"factor/params.c{num_digits}"

    path_forged_poly = PATH_DATA_PIPELINE / "forged_polynomial.poly"
    path_factor_base = PATH_DATA_PIPELINE / "factor_base.fb1.gz"
    path_output_las_forged_relations = PATH_DATA_PIPELINE / "forged_relations.las"
    path_output_las_real_relations = PATH_DATA_PIPELINE / "real_relations.las"
    path_plot_relations = PATH_DATA_PIPELINE / "compare_las.png"

    path_cado_polynomial = PATH_POLYNOMIALS_CADO / f"c{num_digits}.poly"

    # Load the config of cado for this size of modulus
    configs_holder = load_config_from_cado_parameter_file(path_cado_config_file)

    # Set the multithreading
    configs_holder.config_polyselect.__setattr__("t", N_THREADS)

    if not SKIP_ESTIMATE_LOGNORM:
        # Recompute the incr to run a "reduced" polyselect
        original_incr, increased_incr = compute_realistic_incr(
            configs_holder.config_polyselect
        )
        print(f"Increased the incr from {original_incr} to {increased_incr}")
        configs_holder.config_polyselect.__setattr__("incr", increased_incr)

        # Sample a random RSA modulus of the right size
        configs_holder.config_polyselect.__setattr__(
            "n", create_random_rsa_modulus(round(num_digits * log(10) / log(2)))
        )

        # Run the polyselect, parse it and format to CSV
        output_polyselect = polyselect(
            configs_holder.config_polyselect.compile_cmd(), echo=False
        )
        with open("/tmp/truc.polys", "w") as f:
            f.write(output_polyselect)

        degree, records = parse_log_polyselect("/tmp/truc.polys")
        df = write_csv_polyselect("/tmp/polyselect.csv", degree, records)

        # Predict the best lognorms for the actual size specified in the parameters
        lognorms = df["opt_lognorm"]
        predicted_minimal_lognorm = gpd_wrapper(
            lognorms, len(lognorms) * round(increased_incr / original_incr)
        )
        print(f"Prediction lognorm: {predicted_minimal_lognorm}")

    # # Compute actual score of the CADO provided polynomial.
    poly_cado = import_from_cado_file(path_cado_polynomial)
    poly_cado.compute_score()
    print(poly_cado.stats.to_string())

    if not SKIP_FORGING:
        # Extract the infos to directly plug into the forge
        n = poly_cado.n
        degree = poly_cado.degree
        f_coeffs = poly_cado.f
        g_coeffs = poly_cado.g
        lognorm = poly_cado.stats.lognorm
        alpha = poly_cado.stats.alpha
        skew = poly_cado.skew

        # make sure that ad and a_{d_minus_one} are coprimes
        while gcd(f_coeffs[degree - 1], f_coeffs[degree]) != 1:
            f_coeffs[degree - 1] += 1

        # forge the polynomial
        # TODO: find how to call this function
        call_sage(
            "forge_polynomial",
            [
                n,
                degree,
                alpha,
                g_coeffs,
                f_coeffs[degree - 2 :],
                skew,
                f_coeffs[: degree - 2],
                str(path_forged_poly),
            ],
        )

    poly_cado = import_from_cado_file(path_forged_poly)
    poly_cado.compute_score()
    print(poly_cado.stats.to_string())

    if not SKIP_LAS:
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
        forged_relations = parse_log_las(path_output_las_forged_relations)
        avg_forge = sum([int(x) for x in forged_relations["relations"]]) / len(
            forged_relations["relations"]
        )

        print("------------ one LAS done ! -------------------")

        if not SKIP_LAS_CADO_POLY:
            # run the las pipeline on the CADO polynomial
            las(
                configs_holder.config_las.compile_command_makefb(
                    path_cado_polynomial, path_factor_base
                ),
                configs_holder.config_las.compile_command_las(
                    path_cado_polynomial,
                    path_factor_base,
                    path_output_las_real_relations,
                    t=N_THREADS,
                    n_sample=N_THREADS,
                ),
            )
        real_relations = parse_log_las(path_output_las_real_relations)
        avg_real = sum([int(x) for x in real_relations["relations"]]) / len(
            real_relations["relations"]
        )

        # compare the quantity of relations
        print(
            f"Polynomial forged has {avg_forge} relations in average, while the real one had {avg_real}"
        )
        plot_relations(
            path_output_las_real_relations,
            path_output_las_forged_relations,
            path_plot_relations,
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
        if num_digits > 105:
            print(f"Running Pipeline for {num_digits}")
            pipeline_digit(num_digits)


if __name__ == "__main__":
    full_pipeline()
