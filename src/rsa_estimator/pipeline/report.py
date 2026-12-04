import json
import logging
import re
from pathlib import Path

from rsa_estimator.benchmark_report import compile_benchmark_table
from rsa_estimator.logging import logged_step
from rsa_estimator.theory_data import (
    load_theory_data,
    numeric,
    optional_sum,
    published_comparison,
    report_cell,
    report_metrics,
    report_section,
)
from rsa_estimator.time.estimation_las import SECONDS_PER_CORE_YEAR

from .config_pipeline import load_config_for_runners
from .manifest import Manifest

LOGGER = logging.getLogger(__name__)


def path_manifest(config, label):
    return getattr(config, f"path_manifest_{label}")


def load_manifest(config, label, *, allow_missing=False):
    path = getattr(config, f"path_manifest_{label}", None)
    if path is None:
        if allow_missing:
            return {}
        raise AttributeError(f"No manifest path configured for {label}")
    try:
        return Manifest.load(label, Path(path)).dict
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        if not allow_missing:
            raise
        if isinstance(exc, FileNotFoundError):
            LOGGER.debug(
                "No %s manifest at %s; report cells will be blank", label, path
            )
        else:
            LOGGER.warning(
                "Cannot read %s manifest at %s: %s; reporting available results",
                label,
                path,
                exc,
            )
        return {}


def load_data_from_manifests(config, *, allow_missing=False):
    return {
        step: load_manifest(config, step, allow_missing=allow_missing)
        for step in (
            "polyselect",
            "estimation",
            "forging",
            "las",
            "filtering",
            "linalg",
        )
    }


ESTIMATOR_STEPS = {
    "Polyselect": ("01_reduced_polyselect",),
    "Estimation": ("02_estimation_lognorm", "03_estimation_alpha"),
    "Forging": ("04_forging",),
    "LAS": ("05_las_duplicate_removal", "06_las_two_sided", "07_las_one_sided"),
    "Filtering": ("08_filtering",),
    "Linalg": ("09_linalg",),
}


def load_timings_estimator(config, step_groups=None, data=None):
    """Read wall-clock seconds from the latest successful log of each substep.

    Timestamped filenames determine run order. Failed or unfinished runs are
    ignored. Categories sum the available substeps; absent categories are None.
    """
    logs = Path(config.workdir) / "logs"
    timings = {}
    las_in_filt = 0.0
    re_cado_las = re.compile(
        r"CADO command sieve/las finished with return code 0 in ([0-9]+(?:\.[0-9]+)?) seconds"
    )
    for label, steps in (
        ESTIMATOR_STEPS if step_groups is None else step_groups
    ).items():
        durations = []
        for step in steps:
            completed = re.compile(
                rf" - rsa_estimator - INFO - Completed {re.escape(step)} "
                r"in ([0-9]+(?:\.[0-9]+)?) seconds$"
            )
            for path in sorted(logs.glob(f"{step}_*.log"), reverse=True):
                duration = None
                las_sub = 0.0
                with path.open(encoding="utf-8", errors="replace") as logfile:
                    for line in logfile:
                        s = line.rstrip()
                        match = completed.search(s)
                        if match:
                            duration = float(match.group(1))
                        if step == "08_filtering":
                            m_las = re_cado_las.search(s)
                            if m_las:
                                las_sub += float(m_las.group(1))
                if duration is not None:
                    durations.append(duration)
                    if step == "08_filtering":
                        las_in_filt = las_sub
                    break
        timings[label] = sum(durations) if durations else None

    if step_groups is None:
        seen = {}
        if isinstance(data, dict):
            las_data = data.get("las") or {}
            for sl in (las_data.get("slices_precomputed") or []) + (
                las_data.get("active_slices") or []
            ):
                if isinstance(sl, dict) and "q0" in sl and "q1" in sl:
                    seen[(int(sl["q0"]), int(sl["q1"]))] = float(
                        sl.get("wct_seconds", 0.0)
                    )
        if seen:
            slice_wct = sum(seen.values())
        else:
            las_dir = Path(config.workdir) / "04_las"
            slice_wct = 0.0
            if las_dir.is_dir():
                for mp in las_dir.glob("*.meta.json"):
                    try:
                        slice_wct += float(
                            json.loads(mp.read_text()).get("wct_seconds", 0.0)
                        )
                    except (OSError, ValueError, TypeError):
                        pass
        if timings.get("Filtering") is not None and las_in_filt > 0.0:
            timings["Filtering"] = max(0.0, timings["Filtering"] - las_in_filt)
            timings["LAS"] = (timings.get("LAS") or 0.0) + las_in_filt
        if slice_wct > (timings.get("LAS") or 0.0):
            timings["LAS"] = slice_wct
    return timings


@logged_step("07_report", baseline=False)
def runner_build_report(num_digits=None, path_workdir_root=None):
    """Build a Markdown report from the pipeline manifests."""
    config = load_config_for_runners(num_digits, path_workdir_root)
    LOGGER.info("Building estimation report for %s digits", config.num_digits)
    LOGGER.info("Reading results from %s", config.workdir)

    candidate_index = Path(config.workdir) / "candidate_comparison.json"
    if candidate_index.exists():
        from .candidates import load_candidate_selection, write_candidate_report

        selection = load_candidate_selection(config)
        LOGGER.info(
            "Using saved selection: %d candidates", len(selection["candidates"])
        )
        write_candidate_report(config, selection["candidates"], selection["ranking"])
        return

    data = load_data_from_manifests(config, allow_missing=True)
    data_timings = load_timings_estimator(config, data=data)

    theory = load_theory_data(config.num_digits)
    LOGGER.info(
        "Published results: %s",
        "included" if theory is not None else "not available for this digit count",
    )
    report = compile_report(data, data_timings, theory=theory)

    Path(config.path_report).parent.mkdir(parents=True, exist_ok=True)
    with open(config.path_report, "w") as f:
        f.write(report)
    Path(config.path_report).with_name("summary.json").write_text(
        json.dumps(
            {
                "num_digits": getattr(config, "num_digits", None),
                "modulus_bits": getattr(config, "modulus_bits", None),
                "manifests": data,
                "estimator_timings_seconds": data_timings,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    LOGGER.info("Report saved to %s", config.path_report)


def compile_report(data, data_timings=None, *, baseline=False, theory=None):
    """Format all available results, preserving missing cells as dashes."""
    metrics = report_metrics(data, baseline=baseline)
    timing_rows = "\n".join(
        f"| {step} | {seconds:.3f} |" if numeric(seconds) else f"| {step} | - |"
        for step, seconds in (
            data_timings if data_timings is not None else dict.fromkeys(ESTIMATOR_STEPS)
        ).items()
    )
    if baseline:
        polynomial = "## Reference polynomial properties\n\n| Property | Reference |\n| --- | --- |\n"
        polynomial += (
            "\n".join(
                f"| {label} | {report_cell(metrics[label])} |"
                for label in ("Lognorm", "Alpha", "E-score")
            )
            + "\n\n"
        )
    else:
        estimated = report_section(data, "estimation")
        estimation = {
            "Lognorm": estimated.get("estimation_lognorm"),
            "Alpha": estimated.get("estimation_alpha"),
            "E-score": optional_sum(
                estimated.get("estimation_lognorm"), estimated.get("estimation_alpha")
            ),
        }
        polynomial = "## Polynomial properties\n\n| Property | Estimation | Forged |\n| --- | --- | --- |\n"
        polynomial += (
            "\n".join(
                f"| {label} | {report_cell(estimation[label])} | {report_cell(metrics[label])} |"
                for label in estimation
            )
            + "\n\n"
        )
    estimation_note = (
        "" if baseline else "Estimation sums available lognorm and alpha timings. "
    )
    bwc = ""
    if baseline:
        timings = report_section(report_section(data, "linalg"), "timings_rusage")
        bwc = f"""## Full BWC timings

| Metric | Time (seconds) |
| --- | ---: |
| Wall-clock | {report_cell(timings.get("wct_time"))} |
| CPU | {report_cell(timings.get("cpu_time"))} |

"""
    density = metrics["Matrix density"]
    density_text = str(round(density)) if numeric(density) else report_cell(density)
    las_sec = report_section(data, "las")
    filt_sec = report_section(data, "filtering")
    la_sec = report_section(data, "linalg")
    ps_sec = report_section(data, "polyselect")

    extra_sieve_rows = ""
    if las_sec.get("avg_raw_relations") is not None:
        extra_sieve_rows += f"\n| Raw relations per special-q | {report_cell(las_sec.get('avg_raw_relations'))} |"
    if las_sec.get("total_estimated_raw_relations") is not None:
        extra_sieve_rows += f"\n| Estimated total raw relations | {report_cell(las_sec.get('total_estimated_raw_relations'))} |"

    extra_matrix_rows = ""
    if filt_sec.get("q_target") is not None:
        extra_matrix_rows += f"\n| Target qmax | {report_cell(filt_sec.get('q_target'))} |"

    projection_section = ""
    la_proj = report_section(la_sec, "linalg_projection")
    if la_proj:
        ps_cy = None
        if (
            numeric(ps_sec.get("time total cpu"))
            and numeric(ps_sec.get("increased increment"))
            and numeric(ps_sec.get("original increment"))
            and ps_sec["original increment"] > 0
        ):
            nq_orig = ps_sec.get("original_nq", ps_sec.get("increased_nq", 1))
            nq_inc = ps_sec.get("increased_nq", 1)
            if numeric(nq_orig) and numeric(nq_inc) and nq_inc > 0:
                nq_scale = nq_orig / nq_inc
            else:
                nq_scale = 1.0
            ps_cy = (
                float(ps_sec["time total cpu"])
                * (
                    float(ps_sec["increased increment"])
                    / float(ps_sec["original increment"])
                )
                * nq_scale
                / SECONDS_PER_CORE_YEAR
            )
        sieve_pcy = las_sec.get("physical_core_years_total")
        la_spmv_cy = la_proj.get("total_spmv_core_years")
        comm_factor = la_proj.get("comm_overhead", 0.3)
        la_total_cy = la_proj.get(
            "total_core_years",
            la_spmv_cy * (1.0 + float(comm_factor)) if numeric(la_spmv_cy) else None,
        )
        sieve_plus_la = optional_sum(sieve_pcy, la_total_cy)
        total_cy = optional_sum(ps_cy, sieve_plus_la)

        def _fmt_cy(val):
            return f"{val:.2f}" if numeric(val) else "-"

        comm_pct = round(100 * float(comm_factor)) if numeric(comm_factor) else 30
        projection_section = f"""
## Projected factorization cost (physical core-years)

| Stage | Physical core-years |
| --- | ---: |
| Polyselect (CPU core-years) | {_fmt_cy(ps_cy)} |
| Lattice sieving | {_fmt_cy(sieve_pcy)} |
| Linear algebra SpMV (krylov + mksol) | {_fmt_cy(la_spmv_cy)} |
| Linear algebra (with +{comm_pct}% comm factor) | {_fmt_cy(la_total_cy)} |
| Sieving + linear algebra | {_fmt_cy(sieve_plus_la)} |
| Full factorization (including polyselect) | {_fmt_cy(total_cy)} |
"""

    return (
        polynomial
        + f"""## Sieving performance

| Metric | Value |
| --- | --- |
| Relations per special-q | {report_cell(metrics["Relations per special-q"])} |
| Estimated total unique relations | {report_cell(metrics["Estimated unique relations"])} |{extra_sieve_rows}

## Matrix properties

| Property | Value |
| --- | --- |
| Size (rows × columns) | {report_cell(metrics["Matrix rows"])} × {report_cell(metrics["Matrix columns"])} |
| Density | {density_text} |{extra_matrix_rows}

{bwc}## Estimator timings

Wall-clock seconds from the latest successful execution of each substep.
{estimation_note}LAS sums available
duplicate-removal, two-sided, and one-sided timings. Failed attempts are excluded.
A dash means a result or successful timing is unavailable.

| Step | Time (seconds) |
| --- | ---: |
{timing_rows}
{projection_section}{compile_benchmark_table([("Value", data)], theory=theory)}
{published_comparison(data, theory, baseline=baseline)}"""
    )
