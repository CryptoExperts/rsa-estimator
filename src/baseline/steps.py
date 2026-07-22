from rsa_estimator.pipeline.manifest import Manifest
from rsa_estimator.polynomial import import_from_cado_file
from .config_baseline import load_config_for_runners
from rsa_estimator.pipeline.las import run_las, parse_and_export_results_las
from rsa_estimator.pipeline.filtering import run_purge, run_merge, run_replay
from rsa_estimator.pipeline.linalg import update_manifest
import json


def runner_score():
    """Run the score binary to retrieve the stats about the polynomial"""
    config = load_config_for_runners()
    polynomial = import_from_cado_file(config.path_cado_poly)
    polynomial.compute_score()
    with open("score.manifest", 'w') as f:
        json.dump({
            "lognorm": polynomial.stats.lognorm,
            "alpha": polynomial.stats.alpha
        }, f)


def runner_las():
    config = load_config_for_runners()
    run_las(
        config.cado_configs,
        config.path_cado_polynomial,
        config.path_factor_base,
        config.path_relations,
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


def runner_filtering():
    config = load_config_for_runners()

    nrels = compute_nrels(config.path_manifest_las)
    run_purge(config, nrels)

    run_merge(config)

    run_replay(config)




def runner_linalg():
    config = load_config_for_runners()




    pass
