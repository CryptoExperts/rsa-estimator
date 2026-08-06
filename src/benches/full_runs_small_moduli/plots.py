import json
import pathlib

import pandas as pd

from baseline.config_baseline import ConfigBaseline
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline


def parse_results_digits(num_digits):
    path_workdir_root = pathlib.Path(__file__).parent / "data"

    # Parse the estimations and the score
    config = ConfigPipeline.unserialize(path_workdir_root / f"{num_digits}")
    with open(config.path_estimation_lognorm, 'r') as f:
        estimated_lognorm = json.load(f)["estimation_lognorm"]

    with open(config.path_estimation_alpha, 'r') as f:
        estimated_alpha = json.load(f)["estimation_alpha"]


    # Parse the real score
    config = ConfigBaseline.unserialize(path_workdir_root / f"{num_digits}_baseline")
    with open(config.path_manifest_score, 'r') as f:
        score = json.load(f)
        real_lognorm = score["lognorm"]
        real_alpha = score["alpha"]

    return {
        "estimator": {
            "lognorm": estimated_lognorm,
            "alpha": estimated_alpha
        },
        "cado": {
            "lognorm": real_lognorm,
            "alpha": real_alpha
        }
    }




def collect_all_data():
    path_manifest = pathlib.Path(__file__).parent / "data" / "sizes.manifest"
    with open(path_manifest, 'r') as f:
        sizes = json.load(f)["sizes"]

    data = {
        "estimated_lognorm": [],
        "estimated_alpha" : [],
        "real_lognorm": [],
        "real_alpha" : [],
    }
    for num_digits in sizes:
        data_digit = parse_results_digits(num_digits)
        data["estimated_lognorm"].append(data_digit["estimator"]["lognorm"])
        data["estimated_alpha"].append(data_digit["estimator"]["alpha"])
        data["real_lognorm"].append(data_digit["cado"]["lognorm"])
        data["real_alpha"].append(data_digit["cado"]["alpha"])

    return pd.DataFrame(data=data)
