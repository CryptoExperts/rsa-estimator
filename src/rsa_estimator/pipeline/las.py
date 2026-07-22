from rsa_estimator.cado.commands import las
from rsa_estimator.pipeline.linalg import update_manifest
from .config_pipeline import load_config_for_runners
from rsa_estimator.parsing.parse_las import parse_log_las, plot_relations
import logging
from numpy import mean

LOGGER = logging.getLogger(__name__)

def run_las(
    configs_holder, path_polynomial, path_factor_base, path_output_las, mode="estimator", t=None, n_samples=None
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
            mode=mode,
            t=t,
            n_sample=n_samples,
        ),
    )



def parse_and_export_results_las(path_relations):
    relations, timings = parse_log_las(path_relations)
    avg_relations = mean(relations["relations"])
    n_special_q = len(relations["special_q"])
    return {
            "total_relations": sum(relations["relations"]),
            "n_special_q" : n_special_q,
            "avg_relations": avg_relations,
            "timings": timings,
            "relations_details": relations
        }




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

    data = parse_and_export_results_las(config.path_forged_relations)
    update_manifest(config, "las", files=[
        config.path_factor_base,
        config.path_forged_relations,
    ], dict=data)


    if config.path_real_relations.exists():
        plot_relations(
            config.path_real_relations,
            config.path_forged_relations,
            config.path_plot_relations,
        )
        update_manifest(config, "las", files=[
            config.path_plot_relations
        ])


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

    data = parse_and_export_results_las(config.path_real_relations)

    update_manifest(config, "las", files=[
        config.path_factor_base,
        config.path_real_relations,
    ], dict=data)

    if config.path_forged_relations.exists():
        plot_relations(
            config.path_real_relations,
            config.path_forged_relations,
            config.path_plot_relations,
        )
        update_manifest(config, "las", files=[
            config.path_plot_relations
        ])
