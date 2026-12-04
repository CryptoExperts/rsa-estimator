"""Run the 960-bit prospective estimator using the normal Make dependencies."""

import pathlib
import subprocess


def estimate_rsa_960():
    subprocess.run(
        ["make", "prospective_960"],
        cwd=pathlib.Path(__file__).resolve().parents[4],
        check=True,
    )
