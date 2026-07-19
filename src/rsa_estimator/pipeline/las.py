from rsa_estimator.cado.commands import las
from .config_pipeline import load_config_for_runners
from rsa_estimator.parsing.parse_las import parse_log_las, plot_relations
import logging
import json
from numpy import mean

LOGGER = logging.getLogger(__name__)

def run_las(
    configs_holder, path_polynomial, path_factor_base, path_output_las, t, n_samples
):
    LOGGER.info(f"Running Las for polynomial {path_polynomial}. Storing results in {path_output_las}")

    las(
        configs_holder.config_las.compile_command_makefb(
            path_polynomial, path_factor_base
        ),
        configs_holder.config_las.compile_command_las(
            path_polynomial,
            path_factor_base,
            path_output_las,
            t=t,
            n_sample=n_samples,
        ),
    )



def runner_las_forged_poly():
    # Run las only on the forged poly
    config = load_config_for_runners()
    run_las(
        config.cado_configs,
        config.path_forged_poly,
        config.path_factor_base,
        config.path_forged_relations,
        config.n_threads,
        config.n_special_q,
    )
    results = parse_log_las(config.path_forged_relations)
    avg_relations = mean(results["relations"])
    n_special_q = len(results["special_q"])
    #TODO: Parser le temps
    with open("results_las.json", "w") as f:
        json.dump({
            "n_special_q" : n_special_q,
            "avg_relations": avg_relations
        }, f)
    if config.path_real_relations.exists():
        plot_relations(
            config.path_real_relations,
            config.path_forged_relations,
            config.path_plot_relations,
        )


def runner_las_cado_poly():
    # Run las only on the cado poly
    config = load_config_for_runners()
    run_las(
        config.cado_configs,
        config.path_cado_polynomial,
        config.path_factor_base,
        config.path_real_relations,
        config.n_threads,
        config.n_special_q,
    )
    if config.path_forged_relations.exists():
        plot_relations(
            config.path_real_relations,
            config.path_forged_relations,
            config.path_plot_relations,
        )
