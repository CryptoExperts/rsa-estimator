import json
import logging
import math
import os
import pathlib
import sys

from numpy import mean

from rsa_estimator.cado.commands import las, makefb
from rsa_estimator.config import default_fbc_path
from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_las import parse_log_las
from rsa_estimator.time.estimation_las import (
    estimate_total_unique_relations,
    prime_count,
)

from .config_pipeline import load_config_for_runners
from .manifest import Manifest, update_manifest
from .one_sided_las import run_one_sided_las_on_block

LOGGER = logging.getLogger(__name__)


def detect_physical_cores() -> int:
    """Count physical CPU cores visible in the current scheduler affinity mask."""
    try:
        if hasattr(os, "sched_getaffinity"):
            allowed = os.sched_getaffinity(0)
        else:
            allowed = range(os.cpu_count() or 1)
        pairs = set()
        for cpu in allowed:
            topo = pathlib.Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
            pkg = topo / "physical_package_id"
            cid = topo / "core_id"
            if pkg.exists() and cid.exists():
                pairs.add((int(pkg.read_text().strip()), int(cid.read_text().strip())))
        if pairs:
            return len(pairs)
    except OSError:
        pass
    return max(1, (os.cpu_count() or 2) // 2)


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
    seed=None,
):
    LOGGER.info(
        f"Running Las for polynomial {path_polynomial}. Storing results in {path_output_las}"
    )

    extra_kwargs = {"seed": seed} if seed is not None else {}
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
        **extra_kwargs,
    )

    return las(args_las)


def parse_and_export_results_las(path_relations):
    relations = parse_log_las(path_relations)
    total_unique = sum(relations["relations"])
    n_sq = len(relations["relations"])
    total_dups = int(relations.get("total_duplicates", 0))
    total_raw = total_unique + total_dups
    avg_relations = float(mean(relations["relations"])) if n_sq else 0.0
    return {
        "total_relations": total_unique,
        "total_raw_relations": total_raw,
        "total_duplicates": total_dups,
        "n_special_q": n_sq,
        "avg_relations": avg_relations,
        "avg_raw_relations": float(total_raw / n_sq) if n_sq else 0.0,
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


def _effective_qmax(config, default_mult: int) -> int:
    """Return recorded sieving_range.q1 when available, else config qmax."""
    config_las = config.cado_configs.config_las
    manifest_path = getattr(config, "path_manifest_las", None)
    if manifest_path is not None and pathlib.Path(manifest_path).is_file():
        try:
            sr = Manifest.load("las", pathlib.Path(manifest_path)).dict.get(
                "sieving_range"
            )
            if isinstance(sr, dict) and sr.get("q1") is not None:
                return int(sr["q1"])
        except (OSError, ValueError, TypeError):
            pass
    if hasattr(config_las, "qmax"):
        return int(config_las.qmax)
    return default_mult * int(config_las.qmin)


def generate_slice_bounds(
    qmin: int,
    lpb_sq: int,
    step_bits: float = 0.5,
    qmax_cap: int | None = None,
) -> list[tuple[int, int]]:
    """Partition [qmin, 2^lpb_sq) into geometric special-q slices."""
    q_upper = 1 << int(lpb_sq)
    if qmax_cap is not None and qmax_cap > qmin:
        q_upper = min(q_upper, int(qmax_cap))
    slices = []
    qa = int(qmin)
    mult = 2.0 ** float(step_bits)
    while qa < q_upper:
        qb = min(q_upper, max(qa + 2, round(qa * mult)))
        if q_upper - qb < max(1000, int(0.08 * (qb - qa))):
            qb = q_upper
        slices.append((int(qa), int(qb)))
        qa = qb
    return slices


def sieve_slice_if_needed(
    config,
    qa: int,
    qb: int,
    *,
    seed: int = 1,
    path_polynomial=None,
    path_relations=None,
) -> tuple[pathlib.Path, dict]:
    """Benchmark and sample one special-q slice [qa, qb), reusing cached results."""
    if path_polynomial is None:
        path_polynomial = config.path_forged_poly
    if path_relations is None:
        path_relations = config.path_forged_relations_unique
    config_las = config.cado_configs.config_las
    _ensure_factor_base(config, config_las, path_polynomial)
    path_hint_table = _path_hint_table(config)
    margin = getattr(config, "memory_margin", 55)
    t_las = getattr(config, "las_threads", None)

    sample_file = pathlib.Path(f"{path_relations}_{qa}_{qb}")
    meta_file = pathlib.Path(f"{sample_file}.meta.json")
    if sample_file.is_file() and meta_file.is_file():
        return sample_file, json.loads(meta_file.read_text())

    # Warm up the factor-base cache before timing the sample.
    warmup_base = config.path_folder_las / "_warmup.las"
    run_las_on_block(
        config.cado_configs,
        path_polynomial,
        config.path_factor_base,
        warmup_base,
        q0=qa,
        q1=qb,
        t=t_las,
        n_samples=0,
        with_dup_removal=False,
        path_hint_table=path_hint_table,
        memory_margin=margin,
    )
    pathlib.Path(f"{warmup_base}_{qa}_{qb}").unlink(missing_ok=True)

    timings_rusage = run_las_on_block(
        config.cado_configs,
        path_polynomial,
        config.path_factor_base,
        path_relations,
        q0=qa,
        q1=qb,
        t=t_las,
        n_samples=config.n_special_q,
        with_dup_removal=True,
        path_hint_table=path_hint_table,
        memory_margin=margin,
        seed=seed,
    )
    parsed = parse_and_export_results_las(sample_file)
    pcores = detect_physical_cores()
    n_sq = max(1, int(parsed["n_special_q"]))
    wct_s = float(timings_rusage.get("wct_time", 0.0))
    cpu_s = float(timings_rusage.get("cpu_time", 0.0))
    n_primes = float(prime_count(qa, qb))
    meta = {
        "q0": int(qa),
        "q1": int(qb),
        "n_special_q": int(parsed["n_special_q"]),
        "n_primes_slice": n_primes,
        "avg_relations": float(parsed["avg_relations"]),
        "avg_raw_relations": float(parsed["avg_raw_relations"]),
        "total_relations_sample": int(parsed["total_relations"]),
        "total_raw_relations_sample": int(parsed["total_raw_relations"]),
        "total_duplicates_sample": int(parsed["total_duplicates"]),
        "wct_seconds": wct_s,
        "cpu_seconds": cpu_s,
        "physical_cores": pcores,
        "core_seconds_per_sq": (wct_s * pcores) / n_sq,
        "cpu_seconds_per_sq": cpu_s / n_sq,
        "expected_unique_relations": float(parsed["avg_relations"]) * n_primes,
        "expected_raw_relations": float(parsed["avg_raw_relations"]) * n_primes,
        "expected_physical_core_seconds": ((wct_s * pcores) / n_sq) * n_primes,
        "expected_cpu_seconds": (cpu_s / n_sq) * n_primes,
    }
    meta_file.write_text(json.dumps(meta, indent=2))
    return sample_file, meta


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

    if getattr(config, "excess_margin_ratio", None) is not None:
        qmin = int(config_las.qmin)
        step_bits = float(getattr(config, "slice_log2_step", 0.5))
        min_slices = int(getattr(config, "min_slices", 6))
        lpb0, lpb1 = int(config_las.lpb0), int(config_las.lpb1)
        approx_ideals = (2.0**lpb0) / math.log(2.0**lpb0) + (2.0**lpb1) / math.log(
            2.0**lpb1
        )
        stop_mult = 1.45 * (1.0 + float(config.excess_margin_ratio))
        slices = generate_slice_bounds(qmin, lpb1, step_bits=step_bits)

        summaries = []
        cum_unique = 0.0
        try:
            for idx, (qa, qb) in enumerate(slices, 1):
                _, meta = sieve_slice_if_needed(
                    config,
                    qa,
                    qb,
                    seed=idx,
                    path_polynomial=path_polynomial,
                    path_relations=path_relations,
                )
                summaries.append(meta)
                cum_unique += meta["expected_unique_relations"]
                if idx >= min_slices and cum_unique >= stop_mult * approx_ideals:
                    break
        finally:
            if getattr(config, "cleanup_scratch_files", True):
                pathlib.Path(
                    default_fbc_path(
                        path_polynomial, config.path_factor_base, config_las.lim1
                    )
                ).unlink(missing_ok=True)

        tot_primes = sum(s["n_primes_slice"] for s in summaries)
        tot_unique = sum(s["expected_unique_relations"] for s in summaries)
        tot_raw = sum(s["expected_raw_relations"] for s in summaries)
        update_manifest(
            config,
            "las",
            dict={
                "avg_relations": tot_unique / max(1.0, tot_primes),
                "avg_raw_relations": tot_raw / max(1.0, tot_primes),
                "total_estimated_unique_relations": tot_unique,
                "total_estimated_raw_relations": tot_raw,
                "n_special_q": sum(s["n_special_q"] for s in summaries),
                "slices_precomputed": summaries,
                "sieving_range": {"q0": qmin, "q1": summaries[-1]["q1"]},
            },
        )
        _touch_step_stamp(config, "las_duplicate_removal")
        return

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
        seed=1,
    )

    data = parse_and_export_results_las(f"{path_relations}_{qmin}_{qmax}")
    data["total_estimated_unique_relations"] = estimate_total_unique_relations(
        data["avg_relations"], qmin, qmax
    )
    if "avg_raw_relations" in data:
        data["total_estimated_raw_relations"] = estimate_total_unique_relations(
            data["avg_raw_relations"], qmin, qmax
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
    qmin = int(config_las.qmin)
    qmax = _effective_qmax(config, 2)
    bound_large_sq = int(getattr(config, "bound_large_sq", 0))

    _ensure_factor_base(config, config_las, path_polynomial)
    path_hint_table = _path_hint_table(config)

    large_q_interval = _large_q_interval(bound_large_sq, qmax)
    qmax_small_sq = large_q_interval[0] if large_q_interval else qmax

    # Warm up the factor-base cache before timing the sample.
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
            "physical_cores": detect_physical_cores(),
        },
    )

    if not large_q_interval:
        LOGGER.info("Skipping the large-q two-sided warm-up: no enabled interval")
        _touch_step_stamp(config, "las_two_sided")
        return

    qmin_large_sq, qmax_large_sq = large_q_interval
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
    qmax = _effective_qmax(config, 10)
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
