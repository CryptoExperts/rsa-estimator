"""Report reference-polynomial baseline measurements."""

import logging
from pathlib import Path

from rsa_estimator.logging import logged_step
from rsa_estimator.theory_data import load_theory_data
from rsa_estimator.pipeline.report import (
    compile_report,
    load_manifest,
    load_timings_estimator,
)

from .config_baseline import load_config_for_runners

LOGGER = logging.getLogger(__name__)

BASELINE_STEPS = {
    "Polynomial scoring": ("01_baseline_score",),
    "LAS": (
        "02_baseline_las_duplicate_removal",
        "03_baseline_las_two_sided",
        "04_baseline_las_one_sided",
    ),
    "Filtering": ("05_baseline_filtering",),
    "Linalg (full BWC)": ("06_baseline_linalg",),
}


def load_data_from_manifests(config, *, allow_missing=False):
    return {
        step: load_manifest(config, step, allow_missing=allow_missing)
        for step in ("score", "las", "linalg")
    }


@logged_step("07_baseline_report", baseline=True)
def runner_build_report(num_digits=None, path_workdir_root=None):
    """Write a baseline report without requiring pipeline results."""
    config = load_config_for_runners(num_digits, path_workdir_root)
    digits = getattr(config, "num_digits", num_digits)
    LOGGER.info("Building baseline report for %s digits", digits)
    LOGGER.info("Reading results from %s", config.workdir)
    data = load_data_from_manifests(config, allow_missing=True)
    timings = load_timings_estimator(config, BASELINE_STEPS)
    theory = load_theory_data(digits)
    LOGGER.info(
        "Published results: %s",
        "included" if theory is not None else "not available for this digit count",
    )
    # Support saved configurations created before report paths were introduced.
    path = Path(
        getattr(config, "path_report", Path(config.workdir) / "report/report.md")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        compile_report(
            data,
            timings,
            baseline=True,
            theory=theory,
        ),
        encoding="utf-8",
    )
    LOGGER.info("Baseline report saved to %s", path)
