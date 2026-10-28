"""Run the 1024-bit prospective estimator using the normal Make dependencies."""

import pathlib
import subprocess


def estimate_rsa_1024():
    subprocess.run(
        ["make", "prospective"],
        cwd=pathlib.Path(__file__).resolve().parents[4],
        check=True,
    )
