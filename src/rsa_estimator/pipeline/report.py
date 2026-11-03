import logging
import re
from pathlib import Path

from rsa_estimator.benchmark_report import compile_benchmark_table
from rsa_estimator.logging import logged_step
from rsa_estimator.theory_data import (
    load_theory_data,
    published_comparison,
    report_metrics,
    report_section,
    report_cell,
    optional_sum,
    numeric,
)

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


def load_timings_estimator(config, step_groups=None):
    """Read wall-clock seconds from the latest successful log of each substep.

    Timestamped filenames determine run order. Failed or unfinished runs are
    ignored. Categories sum the available substeps; absent categories are None.
    """
    logs = Path(config.workdir) / "logs"
    timings = {}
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
                with path.open(encoding="utf-8", errors="replace") as logfile:
                    for line in logfile:
                        match = completed.search(line.rstrip())
                        if match:
                            duration = float(match.group(1))
                if duration is not None:
                    durations.append(duration)
                    break
        timings[label] = sum(durations) if durations else None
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

    data_timings = load_timings_estimator(config)

    theory = load_theory_data(config.num_digits)
    LOGGER.info(
        "Published results: %s",
        "included" if theory is not None else "not available for this digit count",
    )
    report = compile_report(data, data_timings, theory=theory)

    Path(config.path_report).parent.mkdir(parents=True, exist_ok=True)
    with open(config.path_report, "w") as f:
        f.write(report)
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
    return (
        polynomial
        + f"""## Sieving performance

| Metric | Value |
| --- | --- |
| Relations per special-q | {report_cell(metrics["Relations per special-q"])} |
| Estimated total unique relations | {report_cell(metrics["Estimated unique relations"])} |

## Matrix properties

| Property | Value |
| --- | --- |
| Size (rows × columns) | {report_cell(metrics["Matrix rows"])} × {report_cell(metrics["Matrix columns"])} |
| Density | {density_text} |

{bwc}## Estimator timings

Wall-clock seconds from the latest successful execution of each substep.
{estimation_note}LAS sums available
duplicate-removal, two-sided, and one-sided timings. Failed attempts are excluded.
A dash means a result or successful timing is unavailable.

| Step | Time (seconds) |
| --- | ---: |
{timing_rows}
{compile_benchmark_table([("Value", data)], theory=theory)}
{published_comparison(data, theory, baseline=baseline)}"""
    )
