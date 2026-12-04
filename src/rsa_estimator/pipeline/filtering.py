import hashlib
import logging
import math
import os
import pathlib
import shutil

from rsa_estimator.cado.commands import (
    PurgeError,
    fake_rels,
    merge,
    purge,
    replay,
)
from rsa_estimator.config import default_fbc_path
from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_purge import NegativeExcess, parse_excess_purge
from rsa_estimator.pipeline.las import generate_slice_bounds, sieve_slice_if_needed
from rsa_estimator.time.estimation_las import SECONDS_PER_CORE_YEAR, prime_count

from .config_pipeline import load_config_for_runners
from .manifest import update_manifest

LOGGER = logging.getLogger(__name__)


def local_replay_dir(config) -> pathlib.Path:
    """Return a node-local /tmp scratch directory for replay's binary matrix."""
    workdir = getattr(config, "workdir", getattr(config, "path_folder_filtering", "tmp"))
    key = hashlib.sha1(str(pathlib.Path(workdir).resolve()).encode()).hexdigest()[:12]
    return pathlib.Path(f"/tmp/rsa_est_replay_{os.getuid()}_{key}")


def fake_rels_on_block(config, q0, q1, *, path_polynomial=None, path_sample=None):
    if path_polynomial is None:
        path_polynomial = config.path_forged_poly
    if path_sample is None:
        path_sample = config.path_forged_relations_unique
    args_fake_rels = config.cado_configs.compile_command_fake_rels(
        path_polynomial,
        path_sample,
        config.n_threads,
        config.shrink_factor,
        q0,
        q1,
    )

    fake_rels(
        pathlib.Path(f"{config.path_fake_relations}_{q0}_{q1}"),
        args_fake_rels=args_fake_rels,
    )
    with open(f"{config.path_fake_relations}_{q0}_{q1}") as f:
        return sum(1 for line in f if not line.startswith("#"))


def build_fake_rels(config, *, path_polynomial=None, path_sample=None):
    config_las = config.cado_configs.config_las

    q0 = config_las.qmin
    if hasattr(config_las, "qmax"):
        q1 = config_las.qmax
    else:
        q1 = 10 * q0

    nrels = fake_rels_on_block(
        config, q0, q1, path_polynomial=path_polynomial, path_sample=path_sample
    )

    update_manifest(config, "filtering", dict={"nrels": nrels})

    return nrels


def run_purge(config):
    config_las = config.cado_configs.config_las
    q0 = config_las.qmin
    if hasattr(config_las, "qmax"):
        q1 = config_las.qmax
    else:
        q1 = 10 * q0

    config_filter = config.cado_configs.config_filter
    keep_purge = getattr(config, "keep_purge", None)
    extra = {"keep": keep_purge} if keep_purge is not None else {}

    args_purge = config_filter.compile_purge_command(
        config.path_purged_file,
        f"{config.path_fake_relations}_{q0}_{q1}",
        config.n_threads,
        **extra,
    )

    purge_error = None
    try:
        purge(config.path_log_purge, args_purge)
    except PurgeError as exc:
        purge_error = exc

    try:
        sizes = parse_excess_purge(config.path_log_purge)
    except ValueError as exc:
        if purge_error is not None:
            raise purge_error
        raise PurgeError(exc) from exc
    update_manifest(config, "filtering", dict=sizes)
    if purge_error is not None:
        raise purge_error
    if sizes["excess"] < 0 or sizes["nrows"] == 0:
        LOGGER.error(f"Negative excess({sizes['excess']}): no way to build a matrix")
        raise NegativeExcess(f"Purge produced negative excess: {sizes['excess']}")


def run_merge(config):
    args_merge = config.cado_configs.config_filter.compile_merge_command(
        config.path_merged_file,
        config.path_purged_file,
        config.value_skip_merge,
        config.n_threads,
    )

    merge(args_merge)
    update_manifest(config, "filtering")


def run_replay(config):
    if getattr(config, "excess_margin_ratio", None) is not None:
        rdir = local_replay_dir(config)
        shutil.rmtree(rdir, ignore_errors=True)
        rdir.mkdir(parents=True, exist_ok=True)
        args_replay = config.cado_configs.config_filter.compile_replay_command(
            config.path_purged_file,
            config.path_merged_file,
            rdir / "matrix.bin",
            None,
            int(config.value_skip_merge),
        )
        replay(args_replay)
        shutil.copy2(rdir / "matrix.rw.bin", config.path_matrix_bin_rw)
        shutil.copy2(rdir / "matrix.cw.bin", config.path_matrix_bin_cw)
        for dense_tmp in rdir.glob("matrix.dense*"):
            dense_tmp.unlink(missing_ok=True)
        update_manifest(config, "filtering")
        return

    args_replay = config.cado_configs.config_filter.compile_replay_command(
        config.path_purged_file,
        config.path_merged_file,
        config.path_matrix_bin,
        config.path_index_file,
        getattr(config, "value_skip_merge", None),
    )
    replay(args_replay)
    update_manifest(config, "filtering")


def _generate_fake_slice(
    config,
    q0: int,
    q1: int,
    sample_file: pathlib.Path,
    out_file: pathlib.Path,
    *,
    path_polynomial=None,
) -> int:
    if q1 <= q0:
        out_file.write_text("")
        return 0
    if path_polynomial is None:
        path_polynomial = config.path_forged_poly
    args_fake = config.cado_configs.compile_command_fake_rels(
        path_polynomial,
        config.path_forged_relations_unique,
        int(getattr(config, "fake_rels_threads", 16)),
        config.shrink_factor,
        q0,
        q1,
        sample_path_exact=sample_file,
        seed=171717,
    )
    fake_rels(out_file, args_fake_rels=args_fake)
    with open(out_file, "r") as f:
        return sum(1 for line in f if line and not line.startswith("#"))


def _run_purge_on_files(config, relation_files: list[pathlib.Path]) -> dict:
    config_filter = config.cado_configs.config_filter
    non_empty = [p for p in relation_files if p.exists() and p.stat().st_size > 0]
    args_purge = config_filter.compile_purge_command(
        config.path_purged_file,
        non_empty,
        config.n_threads,
        keep=getattr(config, "keep_purge", None),
    )
    purge_error = None
    try:
        purge(config.path_log_purge, args_purge)
    except PurgeError as exc:
        purge_error = exc
    try:
        sizes = parse_excess_purge(config.path_log_purge)
    except ValueError as exc:
        if purge_error is not None:
            raise purge_error
        raise PurgeError(exc) from exc
    if purge_error is not None or sizes["excess"] <= 0 or sizes["nrows"] == 0:
        raise NegativeExcess(f"Insufficient excess: {sizes}")
    return sizes


def _run_stratified_filtering(config, *, path_polynomial=None, path_sample=None):
    """Find singleton threshold q_thresh by slice bisection, add excess margin, and filter."""
    if path_polynomial is None:
        path_polynomial = config.path_forged_poly
    if path_sample is None:
        path_sample = config.path_forged_relations_unique

    config_las = config.cado_configs.config_las
    qmin = int(config_las.qmin)
    lpb0, lpb1 = int(config_las.lpb0), int(config_las.lpb1)
    step_bits = float(getattr(config, "slice_log2_step", 0.5))
    margin_ratio = float(config.excess_margin_ratio)

    scratch_dir = pathlib.Path(
        f"/tmp/rsa_est_filt_{os.getuid()}_{os.getpid()}_{config.num_digits}"
    )
    scratch_dir.mkdir(parents=True, exist_ok=True)

    approx_ideals = (2.0**lpb0) / math.log(2.0**lpb0) + (2.0**lpb1) / math.log(
        2.0**lpb1
    )
    min_rels_before_purge_check = 0.60 * approx_ideals
    slice_bounds = generate_slice_bounds(qmin, lpb1, step_bits=step_bits)

    collected_slices = []
    cum_unique_rels = 0.0
    try:
        crossing_idx = None
        for idx, (qa, qb) in enumerate(slice_bounds):
            sample_path, meta = sieve_slice_if_needed(
                config,
                qa,
                qb,
                seed=idx + 1,
                path_polynomial=path_polynomial,
                path_relations=path_sample,
            )
            fake_path = scratch_dir / f"fake_{qa}_{qb}.rels"
            _generate_fake_slice(
                config, qa, qb, sample_path, fake_path, path_polynomial=path_polynomial
            )
            collected_slices.append((qa, qb, sample_path, meta, fake_path))
            cum_unique_rels += meta["expected_unique_relations"]

            if cum_unique_rels < min_rels_before_purge_check:
                continue
            try:
                sizes = _run_purge_on_files(
                    config, [item[4] for item in collected_slices]
                )
                LOGGER.info(
                    "Positive excess reached at slice %d [%d, %d): %s",
                    idx + 1,
                    qa,
                    qb,
                    sizes,
                )
                crossing_idx = idx
                break
            except NegativeExcess:
                pass

        if crossing_idx is None:
            raise NegativeExcess(
                f"Failed to reach positive excess up to 2^{lpb1} ({cum_unique_rels:.3e})"
            )

        qa_cross, qb_cross, sample_cross, meta_cross, _ = collected_slices[crossing_idx]
        prefix_files = [item[4] for item in collected_slices[:crossing_idx]]
        prefix_unique_rels = sum(
            item[3]["expected_unique_relations"]
            for item in collected_slices[:crossing_idx]
        )
        prefix_raw_rels = sum(
            item[3]["expected_raw_relations"]
            for item in collected_slices[:crossing_idx]
        )

        lo_q, hi_q = qa_cross, qb_cross
        probe_path = scratch_dir / "fake_probe.rels"
        for _ in range(2):
            mid_q = (lo_q + hi_q) // 2
            if mid_q <= lo_q or mid_q >= hi_q:
                break
            _generate_fake_slice(
                config,
                qa_cross,
                mid_q,
                sample_cross,
                probe_path,
                path_polynomial=path_polynomial,
            )
            try:
                _run_purge_on_files(config, prefix_files + [probe_path])
                hi_q = mid_q
            except NegativeExcess:
                lo_q = mid_q

        q_thresh = hi_q
        primes_cross = float(prime_count(qa_cross, q_thresh))
        unique_rels_thresh = (
            prefix_unique_rels + meta_cross["avg_relations"] * primes_cross
        )
        raw_rels_thresh = (
            prefix_raw_rels + meta_cross["avg_raw_relations"] * primes_cross
        )
        unique_rels_target = unique_rels_thresh * (1.0 + margin_ratio)

        active_slices = []
        final_rel_files = []
        acc_unique = 0.0
        q_target = q_thresh
        for idx, (qa, qb) in enumerate(slice_bounds):
            if idx < len(collected_slices):
                _, _, sample_path, meta, fake_path = collected_slices[idx]
            else:
                sample_path, meta = sieve_slice_if_needed(
                    config,
                    qa,
                    qb,
                    seed=idx + 1,
                    path_polynomial=path_polynomial,
                    path_relations=path_sample,
                )
                fake_path = scratch_dir / f"fake_{qa}_{qb}.rels"
                _generate_fake_slice(
                    config,
                    qa,
                    qb,
                    sample_path,
                    fake_path,
                    path_polynomial=path_polynomial,
                )

            slice_unique = meta["expected_unique_relations"]
            if (
                acc_unique + slice_unique < unique_rels_target
                and idx < len(slice_bounds) - 1
            ):
                final_rel_files.append(fake_path)
                active_slices.append(
                    {**meta, "q_used_end": int(qb), "fraction_used": 1.0}
                )
                acc_unique += slice_unique
                q_target = qb
                continue

            needed_unique = max(0.0, unique_rels_target - acc_unique)
            needed_primes = needed_unique / max(1e-9, meta["avg_relations"])
            frac = min(1.0, max(0.02, needed_primes / max(1.0, meta["n_primes_slice"])))
            if frac >= 0.995:
                q_end = qb
                final_rel_files.append(fake_path)
            else:
                lo_t, hi_t = qa, qb
                for _ in range(28):
                    mid_t = (lo_t + hi_t) // 2
                    if mid_t <= lo_t:
                        break
                    if prime_count(qa, mid_t) < needed_primes:
                        lo_t = mid_t
                    else:
                        hi_t = mid_t
                q_end = max(qa + 2, hi_t)
                tail_path = scratch_dir / f"fake_tail_{qa}_{q_end}.rels"
                _generate_fake_slice(
                    config,
                    qa,
                    q_end,
                    sample_path,
                    tail_path,
                    path_polynomial=path_polynomial,
                )
                final_rel_files.append(tail_path)
                frac = float(prime_count(qa, q_end)) / max(1.0, meta["n_primes_slice"])

            primes_used = float(prime_count(qa, q_end))
            active_slices.append(
                {
                    **meta,
                    "q_used_end": int(q_end),
                    "fraction_used": frac,
                    "n_primes_used": primes_used,
                    "expected_unique_relations": meta["avg_relations"] * primes_used,
                    "expected_raw_relations": meta["avg_raw_relations"] * primes_used,
                    "expected_physical_core_seconds": meta["core_seconds_per_sq"]
                    * primes_used,
                    "expected_cpu_seconds": meta["cpu_seconds_per_sq"] * primes_used,
                }
            )
            q_target = int(q_end)
            break

        total_fake_rels = 0
        for rf in final_rel_files:
            with open(rf, "r") as fp:
                total_fake_rels += sum(
                    1 for line in fp if line and not line.startswith("#")
                )

        sizes = _run_purge_on_files(config, final_rel_files)
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)
        if getattr(config, "cleanup_scratch_files", True):
            pathlib.Path(
                default_fbc_path(
                    path_polynomial, config.path_factor_base, config_las.lim1
                )
            ).unlink(missing_ok=True)

    tot_primes = sum(s.get("n_primes_used", s["n_primes_slice"]) for s in active_slices)
    tot_unique = sum(s["expected_unique_relations"] for s in active_slices)
    tot_raw = sum(s["expected_raw_relations"] for s in active_slices)
    tot_pcore_s = sum(s["expected_physical_core_seconds"] for s in active_slices)
    tot_cpu_s = sum(s["expected_cpu_seconds"] for s in active_slices)
    tot_sample_sq = sum(s["n_special_q"] for s in active_slices)
    tot_sample_cpu = sum(s["cpu_seconds"] for s in active_slices)
    tot_sample_wct = sum(s["wct_seconds"] for s in active_slices)

    update_manifest(
        config,
        "filtering",
        dict={
            "nrels": int(total_fake_rels),
            **sizes,
            "sieve_lpb": [lpb0, lpb1],
            "excess_margin_ratio": margin_ratio,
            "q_threshold": int(q_thresh),
            "q_target": int(q_target),
            "unique_relations_threshold": unique_rels_thresh,
            "raw_relations_threshold": raw_rels_thresh,
            "filter_relations_threshold": unique_rels_thresh,
            "filter_relations_target": unique_rels_target,
        },
    )

    bound_large = int(getattr(config, "bound_large_sq", 0))
    las_updates = {
        "avg_relations": tot_unique / max(1.0, tot_primes),
        "avg_raw_relations": tot_raw / max(1.0, tot_primes),
        "total_estimated_unique_relations": tot_unique,
        "total_estimated_raw_relations": tot_raw,
        "n_special_q": int(tot_sample_sq),
        "sieving_range": {"q0": qmin, "q1": int(q_target)},
        "active_slices": active_slices,
        "physical_core_seconds_total": tot_pcore_s,
        "physical_core_years_total": tot_pcore_s / SECONDS_PER_CORE_YEAR,
    }
    if not (0 < bound_large < int(q_target)):
        eff_sample_cpu = (tot_cpu_s / max(1.0, tot_primes)) * tot_sample_sq
        las_updates.update(
            {
                "timings_rusage_small_sq": {
                    "cpu_time": eff_sample_cpu if tot_sample_sq else tot_sample_cpu,
                    "wct_time": tot_sample_wct,
                },
                "relations_small_sq": {"n_special_q": int(tot_sample_sq)},
                "two_sided_metadata": {"q0": qmin, "q1": int(q_target)},
                "timing_estimates": {
                    "two_sided": {
                        "q0": qmin,
                        "q1": int(q_target),
                        "cpu_seconds_per_sq": tot_cpu_s / max(1.0, tot_primes),
                        "estimated_cpu_seconds": tot_cpu_s,
                    },
                    "one_sided": {
                        "q0": None,
                        "q1": None,
                        "cpu_seconds_per_sq": None,
                        "estimated_cpu_seconds": None,
                    },
                    "total_estimated_cpu_seconds": tot_cpu_s,
                },
            }
        )
    update_manifest(config, "las", dict=las_updates)

    LOGGER.info("Purge done (q_thresh=%d, q_target=%d)", q_thresh, q_target)
    run_merge(config)
    LOGGER.info("Merge done")
    run_replay(config)
    LOGGER.info("Replay done")


@logged_step("08_filtering", baseline=False)
def runner_filtering(
    num_digits=None, path_workdir_root=None, *, candidate_workdir=None
):
    if candidate_workdir is None:
        config = load_config_for_runners(num_digits, path_workdir_root)
    else:
        config = load_config_for_runners(
            num_digits, path_workdir_root, candidate_workdir=candidate_workdir
        )

    run_filtering(config)


def run_filtering(config, *, path_polynomial=None, path_sample=None):
    """Generate sampled fake relations and run purge, merge, and replay."""
    if getattr(config, "excess_margin_ratio", None) is not None:
        _run_stratified_filtering(
            config, path_polynomial=path_polynomial, path_sample=path_sample
        )
        return

    nrels = build_fake_rels(
        config, path_polynomial=path_polynomial, path_sample=path_sample
    )
    LOGGER.info(f"{nrels} fake relations have been created")

    run_purge(config)
    LOGGER.info("Purge done")
    run_merge(config)
    LOGGER.info("Merge done")
    run_replay(config)
    LOGGER.info("Replay done")
