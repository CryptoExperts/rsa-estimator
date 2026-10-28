import logging
import re
from pathlib import Path

from rsa_estimator.logging import logged_step
from rsa_estimator.theory_data import load_theory_data, published_comparison

from .config_pipeline import load_config_for_runners
from .manifest import Manifest

LOGGER = logging.getLogger(__name__)


def path_manifest(config, label):
    return getattr(config, f"path_manifest_{label}")


def load_manifest(config, label):
    path = path_manifest(config, label)
    if path.exists():
        return Manifest.load(label, path).dict
    else:
        raise FileNotFoundError


def load_data_from_manifests(config):
    data = {
        step: load_manifest(config, step)
        for step in [
            "polyselect",
            "estimation",
            "forging",
            "las",
            "filtering",
            "linalg",
        ]
    }
    return data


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
        import json
        from .candidates import write_candidate_report

        selection = json.loads(candidate_index.read_text())
        LOGGER.info(
            "Using saved selection: %d candidates", len(selection["candidates"])
        )
        write_candidate_report(config, selection["candidates"], selection["ranking"])
        return

    data = load_data_from_manifests(config)

    data_timings = load_timings_estimator(config)

    theory = load_theory_data(config.num_digits)
    LOGGER.info(
        "Published results: %s",
        "included" if theory is not None else "not available for this digit count",
    )
    report = compile_report(data, data_timings, theory=theory)

    with open(config.path_report, "w") as f:
        f.write(report)
    LOGGER.info("Report saved to %s", config.path_report)


def compile_report(data, data_timings=None, *, baseline=False, theory=None):
    """Format pipeline results as Markdown headings and tables."""
    timing_rows = "\n".join(
        f"| {step} | {seconds:.3f} |" if seconds is not None else f"| {step} | N/A |"
        for step, seconds in (
            data_timings if data_timings is not None else dict.fromkeys(ESTIMATOR_STEPS)
        ).items()
    )
    if baseline:
        score = data["score"]
        polynomial = f"""## Reference polynomial properties

| Property | Reference |
| --- | --- |
| Lognorm | {score["lognorm"]} |
| Alpha | {score["alpha"]} |
| E-score | {score["lognorm"] + score["alpha"]} |

"""
    else:
        polynomial = f"""## Polynomial properties

| Property | Estimation | Forged |
| --- | --- | --- |
| Lognorm | {data["estimation"]["estimation_lognorm"]} | {data["forging"]["lognorm"]} |
| Alpha | {data["estimation"]["estimation_alpha"]} | {data["forging"]["alpha"]} |
| E-score | {data["estimation"]["estimation_lognorm"] + data["estimation"]["estimation_alpha"]} | {data["forging"]["lognorm"] + data["forging"]["alpha"]} |

"""
    estimation_note = (
        "" if baseline else "Estimation sums available lognorm and alpha timings. "
    )
    bwc = ""
    if baseline:
        timings = data["linalg"].get("timings_rusage", {})
        bwc = f"""## Full BWC timings

| Metric | Time (seconds) |
| --- | ---: |
| Wall-clock | {timings.get("wct_time", "N/A")} |
| CPU | {timings.get("cpu_time", "N/A")} |

"""
    return (
        polynomial
        + f"""## Sieving performance

| Metric | Value |
| --- | --- |
| Relations per special-q | {data["las"]["avg_relations"]} |
| Estimated total unique relations | {data["las"]["total_estimated_unique_relations"]} |

## Matrix properties

| Property | Value |
| --- | --- |
| Size (rows × columns) | {data["linalg"]["shape"][0]} × {data["linalg"]["shape"][1]} |
| Density | {round(data["linalg"]["density"])} |

{bwc}## Estimator timings

Wall-clock seconds from the latest successful execution of each substep.
{estimation_note}LAS sums available
duplicate-removal, two-sided, and one-sided timings. Failed attempts are excluded.
N/A means no successful timing was found in the Python step logs.

| Step | Time (seconds) |
| --- | ---: |
{timing_rows}
{published_comparison(data, theory, baseline=baseline)}"""
    )
