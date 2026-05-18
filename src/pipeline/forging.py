import json
import logging
import os
import pathlib
import subprocess
from math import gcd

from polynomial import import_from_cado_file

LOGGER_FORGE = logging.getLogger("rsa_estimator.pipeline.forge")


def forge_one_polynomial(
    n,
    degree,
    alpha,
    skew,
    f_coeffs,
    g_coeffs,
    projective_primes,
    path_data_pipeline,
    forged_poly_filename,
    n_paths,
):

    # make sure that the ad has is divisible by the projective primes
    product_projective_primes = 1
    for p in projective_primes:
        product_projective_primes *= p
    f_coeffs[-1] = (
        round(f_coeffs[-1] / product_projective_primes) * product_projective_primes
    )

    # make sure that ad and a_{d_minus_one} are coprimes
    while gcd(f_coeffs[degree - 1], f_coeffs[degree]) != 1:
        f_coeffs[degree - 1] += 1

    # forge some polynomials
    num_candidates = call_sage(
        "forge_polynomial",
        [
            n,
            degree,
            alpha,
            g_coeffs,
            f_coeffs[degree - 2 :],
            skew,
            f_coeffs[: degree - 2],
            str(path_data_pipeline),
            n_paths,
        ],
    )
    num_candidates = int(num_candidates)
    find_and_store_best_candidate(
        str(path_data_pipeline), num_candidates, alpha, forged_poly_filename
    )
    return num_candidates


def find_and_store_best_candidate(
    path_data_pipeline, num_candidates, target_alpha, forged_poly_filename
):
    candidates = {}
    for i in range(num_candidates):
        polynomial_file = os.path.join(path_data_pipeline, f"candidate_{i}")
        candidate = import_from_cado_file(polynomial_file)
        candidate.compute_score()
        candidates[i] = candidate
    best_candidate_key = min(
        candidates, key=lambda x: abs(candidates[x].stats.alpha - target_alpha)
    )
    best_candidate = candidates[best_candidate_key]
    LOGGER_FORGE.info(
        f"Logged the best candidate in {os.path.join(path_data_pipeline, forged_poly_filename)}"
    )
    best_candidate.export_to_file(
        os.path.join(path_data_pipeline, forged_poly_filename),
        header="Forged Polynomial",
    )


def call_sage(function_name: str, *args):
    sage_bridge_logger = logging.getLogger("rsa_estimator.sage_bridge")

    path_sage = pathlib.Path("/home/nicolas/miniforge3/envs/sage/bin/sage")
    sage_bridge_logger.info(f"Path set for Sage executable: {path_sage}")

    path_sage_bridge = (
        pathlib.Path(__file__).parent / "../polynomial_generation/sage_bridge.py"
    ).resolve()
    sage_bridge_logger.info(f"Path set for Python bridge with Sage: {path_sage_bridge}")

    payload = {
        "function": function_name,
        "args": args,
    }
    try:
        proc = subprocess.run(
            [
                path_sage,
                "-python",
                str(path_sage_bridge),
                json.dumps(payload),
            ],
            check=True,
            stdout=subprocess.PIPE,
            text=True,
            cwd=str(pathlib.Path(__file__).parent / "../.."),
        )
        return json.loads(proc.stdout)["result"]
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Sage call failed\n"
            f"Command: {e.cmd}\n"
            f"Return code: {e.returncode}\n"
            f"STDOUT:\n{e.stdout}\n"
            f"STDERR:\n{e.stderr}"
        ) from e
