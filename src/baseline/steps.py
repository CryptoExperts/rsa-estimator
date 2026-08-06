import json
import logging

from rsa_estimator.pipeline.filtering import run_merge, run_purge, run_replay
from rsa_estimator.pipeline.las import parse_and_export_results_las, run_las
from rsa_estimator.pipeline.linalg import update_manifest
from rsa_estimator.pipeline.manifest import Manifest
from rsa_estimator.polynomial import import_from_cado_file

from .config_baseline import load_config_for_runners

LOGGER = logging.getLogger(__name__)


def runner_score(num_digits=None, path_workdir=None):
    """Run the score binary to retrieve the stats about the polynomial"""
    config = load_config_for_runners(num_digits, path_workdir)
    polynomial = import_from_cado_file(config.path_cado_polynomial)
    polynomial.compute_score()
    print(f"Score stored at {config.path_manifest_score}")
    with open(config.path_manifest_score, 'w') as f:
        json.dump({
            "lognorm": polynomial.stats.lognorm,
            "alpha": polynomial.stat.alpha
        }, f)




def runner_las(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)
    run_las(
        config.cado_configs,
        config.path_cado_polynomial,
        config.path_factor_base,
        config.path_relations,
        t=config.n_threads,
        mode="baseline"
    )
    data = parse_and_export_results_las(config.path_relations)

    update_manifest(config, "las", files=[
        config.path_factor_base,
        config.path_relations,
    ], dict=data)



def compute_nrels(path_manifest):
    manifest = Manifest.load("las", path_manifest)
    return sum(manifest.dict["relations_details"]["relations"])


def runner_filtering(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)

    nrels = compute_nrels(config.path_manifest_las)
    run_purge(config, nrels, mode="baseline")

    run_merge(config)

    run_replay(config)




def runner_linalg(num_digits=None, path_workdir=None):
    config = load_config_for_runners(num_digits, path_workdir)
    #TODO
    pass
