import logging
import pathlib
import sys

from numpy import mean

from rsa_estimator.cado.commands import las, makefb
from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_las import parse_log_las
from rsa_estimator.pipeline.linalg import update_manifest
from rsa_estimator.time.estimation_las import estimate_total_unique_relations

from .config_pipeline import load_config_for_runners
from .one_sided_las import run_one_sided_las_on_block

LOGGER = logging.getLogger(__name__)


def run_las_on_block(
    configs_holder,
    path_polynomial,
    path_factor_base,
    path_output_las,
    q0,
    q1,
    t=None,
    n_samples=None,
    with_dup_removal=False,
    path_hint_table=None,
    memory_margin=55,
):
    LOGGER.info(
        f"Running Las for polynomial {path_polynomial}. Storing results in {path_output_las}"
    )

    args_las = configs_holder.config_las.compile_command_las(
        path_polynomial,
        path_factor_base,
        path_output_las,
        q0=q0,
        q1=q1,
        n_sample=n_samples,
        t=t,
        with_dup_removal=with_dup_removal,
        path_hint_table=path_hint_table,
        memory_margin=memory_margin,
    )

    timings_rusage = las(args_las)
    return timings_rusage


def parse_and_export_results_las(path_relations):
    relations = parse_log_las(path_relations)
    avg_relations = mean(relations["relations"])
    return {
        "total_relations": sum(relations["relations"]),
        "n_special_q": len(relations["relations"]),
        "avg_relations": avg_relations,
        "relations_details": relations,
    }


def parse_and_export_results_las_main():
    print(parse_and_export_results_las(sys.argv[1]))


def _large_q_interval(bound_large_sq, qmax):
    if 0 < bound_large_sq < qmax:
        return bound_large_sq, qmax
    return None


def _touch_step_stamp(config, step):
    (config.path_folder_las / f"{step}.stamp").touch()


def _ensure_factor_base(config, config_las, path_polynomial):
    if not config.path_factor_base.exists():
        args_makefb = config_las.compile_command_makefb(
            path_polynomial, config.path_factor_base
        )
        makefb(args_makefb)


def _path_hint_table(config):
    if not hasattr(config, "path_hint_table"):
        return None
    path_hint_table = pathlib.Path(config.path_hint_table)
    assert path_hint_table.exists()
    return path_hint_table


@logged_step("05_las_duplicate_removal", baseline=False)
def runner_las_duplicate_removal(
    num_digits=None, path_workdir_root=None, *, candidate_workdir=None
):
    """Measure unique relations with CADO duplicate removal enabled."""
    if candidate_workdir is None:
        config = load_config_for_runners(num_digits, path_workdir_root)
    else:
        config = load_config_for_runners(
            num_digits, path_workdir_root, candidate_workdir=candidate_workdir
        )
    run_las_duplicate_removal(
        config, config.path_forged_poly, config.path_forged_relations_unique
    )


def run_las_duplicate_removal(config, path_polynomial, path_relations):
    config_las = config.cado_configs.config_las

    if hasattr(config_las, "qmax"):
        qmin, qmax = int(config_las.qmin), int(config_las.qmax)
    else:
        qmin = int(config_las.qmin)
        qmax = 10 * qmin

    _ensure_factor_base(config, config_las, path_polynomial)
    path_hint_table = _path_hint_table(config)

    run_las_on_block(
        config.cado_configs,
        path_polynomial,
        config.path_factor_base,
        path_relations,
        q0=qmin,
        q1=qmax,
        t=getattr(config, "las_threads", None),
        n_samples=config.n_special_q,
        memory_margin=getattr(config, "memory_margin", 55),
        with_dup_removal=True,
        path_hint_table=path_hint_table,
    )

    # We count the number of special-q and average them. We store the results in the manifest
    data = parse_and_export_results_las(f"{path_relations}_{qmin}_{qmax}")

    # Compute the total estimatesd relations
    data["total_estimated_unique_relations"] = estimate_total_unique_relations(
        data["avg_relations"], qmin, qmax
    )

    update_manifest(config, "las", dict=data)
    _touch_step_stamp(config, "las_duplicate_removal")


@logged_step("06_las_two_sided", baseline=False)
def runner_las_two_sided(
    num_digits=None, path_workdir_root=None, *, candidate_workdir=None
):
    """Run the two-sided LAS timing benchmarks for a forged polynomial."""
    if candidate_workdir is None:
        config = load_config_for_runners(num_digits, path_workdir_root)
    else:
        config = load_config_for_runners(
            num_digits, path_workdir_root, candidate_workdir=candidate_workdir
        )
    run_las_two_sided(config, config.path_forged_poly, config.path_forged_relations)


def run_las_two_sided(config, path_polynomial, path_relations):
    config_las = config.cado_configs.config_las
    if hasattr(config_las, "qmax"):
        qmin, qmax = int(config_las.qmin), int(config_las.qmax)
    else:
        qmin = int(config_las.qmin)
        qmax = 2 * qmin
    bound_large_sq = int(getattr(config, "bound_large_sq", 0))

    _ensure_factor_base(config, config_las, path_polynomial)
    path_hint_table = _path_hint_table(config)

    large_q_interval = _large_q_interval(bound_large_sq, qmax)
    qmax_small_sq = large_q_interval[0] if large_q_interval else qmax

    # # We want to estimate the timings "in production". To do so, we first launch a fake run with n_samples = 0 to load the cached factor path_factor_base
    run_las_on_block(
        config.cado_configs,
        path_polynomial,
        config.path_factor_base,
        path_relations,
        q0=qmin,
        q1=qmax_small_sq,
        t=getattr(config, "las_threads", None),
        n_samples=0,
        with_dup_removal=False,
        path_hint_table=path_hint_table,
        memory_margin=config.memory_margin if hasattr(config, "memory_margin") else 55,
    )

    # # Then we launch it for real. We remove dup removal and the hint file
    timings_rusage = run_las_on_block(
        config.cado_configs,
        path_polynomial,
        config.path_factor_base,
        path_relations,
        q0=qmin,
        q1=qmax_small_sq,
        t=getattr(config, "las_threads", None),
        n_samples=config.n_special_q,
        with_dup_removal=False,
        path_hint_table=path_hint_table,
        memory_margin=config.memory_margin if hasattr(config, "memory_margin") else 55,
    )

    data = parse_and_export_results_las(f"{path_relations}_{qmin}_{qmax_small_sq}")
    update_manifest(
        config,
        "las",
        dict={
            "timings_rusage_small_sq": timings_rusage,
            "relations_small_sq": data,
            "two_sided_metadata": {"q0": qmin, "q1": qmax_small_sq},
        },
    )

    if not large_q_interval:
        LOGGER.info("Skipping the large-q two-sided warm-up: no enabled interval")
        _touch_step_stamp(config, "las_two_sided")
        return

    qmin_large_sq, qmax_large_sq = large_q_interval
    # We want to estimate the timings "in production". To do so, we first launch a fake run with n_samples = 0 to load the cached factor path_factor_base
    LOGGER.debug("Large special-q range: %s to %s", qmin_large_sq, qmax_large_sq)
    run_las_on_block(
        config.cado_configs,
        path_polynomial,
        config.path_factor_base,
        path_relations,
        q0=qmin_large_sq,
        q1=qmax_large_sq,
        t=getattr(config, "las_threads", None),
        n_samples=0,
        with_dup_removal=False,
        path_hint_table=path_hint_table,
        memory_margin=config.memory_margin if hasattr(config, "memory_margin") else 55,
    )

    _touch_step_stamp(config, "las_two_sided")


@logged_step("07_las_one_sided", baseline=False)
def runner_las_one_sided(
    num_digits=None, path_workdir_root=None, *, candidate_workdir=None
):
    """Run the one-sided LAS benchmark independently of two-sided LAS."""
    if candidate_workdir is None:
        config = load_config_for_runners(num_digits, path_workdir_root)
    else:
        config = load_config_for_runners(
            num_digits, path_workdir_root, candidate_workdir=candidate_workdir
        )
    run_las_one_sided(config)


def run_las_one_sided(config, path_polynomial=None):
    config_las = config.cado_configs.config_las
    if hasattr(config_las, "qmax"):
        qmax = int(config_las.qmax)
    else:
        qmax = 10 * config_las.qmin
    bound_large_sq = int(getattr(config, "bound_large_sq", 0))

    large_q_interval = _large_q_interval(bound_large_sq, qmax)
    if not large_q_interval:
        LOGGER.info("Skipping one-sided LAS: no enabled large-q interval")
        _touch_step_stamp(config, "las_one_sided")
        return

    if path_polynomial is None:
        run_one_sided_las_on_block(config, *large_q_interval)
    else:
        run_one_sided_las_on_block(
            config, *large_q_interval, path_polynomial=path_polynomial
        )
    _touch_step_stamp(config, "las_one_sided")
