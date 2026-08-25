import logging

from numpy import mean

from rsa_estimator.cado.commands import las, las_without_makefb
from rsa_estimator.parsing.parse_las import parse_log_las, plot_relations
from rsa_estimator.pipeline.linalg import update_manifest

from .config_pipeline import load_config_for_runners

LOGGER = logging.getLogger(__name__)



def run_las_on_block(
    configs_holder, path_polynomial, path_factor_base, path_output_las, q0, q1, t=None, n_samples=None, with_makefb=True
):
    LOGGER.info(f"Running Las for polynomial {path_polynomial}. Storing results in {path_output_las}")

    args_las =   configs_holder.config_las.compile_command_las(
        path_polynomial,
        path_factor_base,
        path_output_las,
        q0=q0,
        q1=q1,
        t=t,
        n_sample=n_samples,
    )

    if with_makefb:
        args_makefb = configs_holder.config_las.compile_command_makefb(
            path_polynomial, path_factor_base
        )
        las(
            args_makefb,
            args_las
        )
    else:
        las_without_makefb(
            args_las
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




def runner_las_forged_poly(num_digits=None, path_workdir_root=None):
    # Run las only on the forged poly
    config = load_config_for_runners(num_digits, path_workdir_root)
    qmin = config.cado_configs.config_las.qmin
    run_las_on_block(
        config.cado_configs,
        config.path_forged_poly,
        config.path_factor_base,
        config.path_forged_relations,
        q0=qmin,
        q1=2*qmin,
        t=config.n_threads,
        n_samples=config.n_special_q,
    )

    data = parse_and_export_results_las(f"{config.path_forged_relations}_{qmin}_{2*qmin}")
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
