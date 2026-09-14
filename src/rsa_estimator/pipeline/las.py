import logging
import sys

from numpy import mean

from rsa_estimator.cado.commands import las, makefb
from rsa_estimator.parsing.parse_las import parse_log_las, plot_relations
from rsa_estimator.pipeline.linalg import update_manifest

from .config_pipeline import load_config_for_runners

LOGGER = logging.getLogger(__name__)



def run_las_on_block(
    configs_holder, path_polynomial, path_factor_base, path_output_las, q0, q1, t=None, n_samples=None, with_dup_removal=False, path_hint_table=None
):
    LOGGER.info(f"Running Las for polynomial {path_polynomial}. Storing results in {path_output_las}")

    args_las =   configs_holder.config_las.compile_command_las(
        path_polynomial,
        path_factor_base,
        path_output_las,
        q0=q0,
        q1=q1,
        n_sample=n_samples,
        t=t,
        with_dup_removal=with_dup_removal,
        path_hint_table=path_hint_table
    )

    timings_rusage = las(
        args_las
    )
    return timings_rusage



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

def parse_and_export_results_las_main():
    print(parse_and_export_results_las(sys.argv[1]))

def runner_las_forged_poly(num_digits=None, path_workdir_root=None):
    # Run las only on the forged poly
    config = load_config_for_runners(num_digits, path_workdir_root)
    config_las = config.cado_configs.config_las
    qmin = config.cado_configs.config_las.qmin
    if hasattr(config_las, "num_slices_sq_expected"):
        qmax_estimated = qmin + config_las.qrange * config.num_slices_sq_expected
    else:
        qmax_estimated = 2 * qmin

    # Build the factor basis if it does not exist yet
    if not config.path_factor_base.exists():
        args_makefb = config.cado_configs.config_las.compile_command_makefb(
            config.path_forged_poly, config.path_factor_base
        )
        makefb(args_makefb)

    if hasattr(config, "path_hint_table"):
        path_hint_table = config.path_hint_table
    else:
        path_hint_table = None

    # Do a first run of LAS: the goal of this one is just to estimate the number
    # of unique relations per special-q, without bothering with the timings.
    # So we enable the dup removal, and the hint file if it exists

    timings_rusage = run_las_on_block(
        config.cado_configs,
        config.path_forged_poly,
        config.path_factor_base,
        config.path_forged_relations_unique,
        q0=qmin,
        q1=qmax_estimated,
        t=config.n_threads,
        n_samples=config.n_special_q,
        with_dup_removal=True,
        path_hint_table=path_hint_table
    )

    # We count the number of special-q and average them. We store the results in the manifest
    data = parse_and_export_results_las(f"{config.path_forged_relations_unique}_{qmin}_{qmax_estimated}")
    update_manifest(config, "las", files=[
        config.path_factor_base,
        config.path_forged_relations_unique,
    ], dict=data)



    # We then measure the cose of the 2-sided sieving. The upper bound for special-q is either
    #   - the `lim` of the parameters that delineates the "small" and "large" sq
    #   - the max estimated if it is set
    # we take the smallest of both

    if config_las.lim1 < qmax_estimated:
        qmax_small_sq = config_las.lim1

        # We want to estimate the timings "in production". To do so, we first launch a fake run with n_samples = 0 to load the cached factor path_factor_base
        run_las_on_block(
            config.cado_configs,
            config.path_forged_poly,
            config.path_factor_base,
            config.path_forged_relations,
            q0=qmin,
            q1=qmax_small_sq,
            t=config.n_threads,
            n_samples=0,
            with_dup_removal=False,
            path_hint_table=None
        )

        # Then we launch it for real. We remove dup removal and the hint file
        timings_rusage = run_las_on_block(
            config.cado_configs,
            config.path_forged_poly,
            config.path_factor_base,
            config.path_forged_relations,
            q0=qmin,
            q1=qmax_estimated,
            t=config.n_threads,
            n_samples=config.n_special_q,
            with_dup_removal=False,
            path_hint_table=None
        )


        update_manifest(
            config,
            "las",
            files=[f"{config.path_forged_relations}_{qmin}_{qmax_small_sq}"],
            dict={
                "timings_rusage":timings_rusage
            }
        )

    else:
        update_manifest(
            config,
            "las",
            files=[f"{config.path_forged_relations}_{qmin}_{qmax_estimated}"],
            dict={
                "timings_rusage":timings_rusage
            }
        )
