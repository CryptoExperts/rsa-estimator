"""Compute LAS CPU estimates from saved benchmarks and refresh reports."""

import argparse
import logging
import os
import sys
from pathlib import Path

from rsa_estimator.logging import logged_step
from rsa_estimator.pipeline.manifest import Manifest
from rsa_estimator.theory_data import numeric, report_section
from rsa_estimator.time.estimation_las import compute_las_timing_estimates

LOGGER = logging.getLogger(__name__)


def compute_saved_config(config):
    """Merge derived estimates into LAS results, including older benchmark files."""
    path = Path(config.path_manifest_las)
    if not path.is_file():
        LOGGER.info("No LAS manifest at %s; no timings to compute", path)
        return compute_las_timing_estimates({})
    manifest = Manifest.load("las", path)
    data = manifest.dict
    settings = getattr(getattr(config, "cado_configs", None), "config_las", None)
    recorded_range = report_section(data, "sieving_range")
    if numeric(recorded_range.get("q0")):
        q0 = recorded_range["q0"]
    else:
        q0 = getattr(settings, "qmin", None)
    if numeric(recorded_range.get("q1")):
        q1 = recorded_range["q1"]
    else:
        q1 = getattr(settings, "qmax", None)
    if numeric(q0) and numeric(q1) and 2 <= q0 < q1:
        bound = getattr(config, "bound_large_sq", 0)
        split = bound if numeric(bound) and 0 < bound < q1 else q1
        data["sieving_range"] = {"q0": q0, "q1": q1}
        # Older two-sided manifests contain samples but no interval metadata.
        # Recorded bounds take precedence over the saved configuration.
        for label, start, end in (
            ("two_sided_metadata", q0, split),
            ("one_sided_metadata", split, q1),
        ):
            metadata = dict(report_section(data, label))
            if 2 <= start < end:
                if metadata.get("q0") is None:
                    metadata["q0"] = start
                if metadata.get("q1") is None:
                    metadata["q1"] = end
                data[label] = metadata
    estimates = compute_las_timing_estimates(data)
    data["timing_estimates"] = estimates
    manifest.dump()
    LOGGER.info("LAS timing estimates saved to %s", path)
    return estimates


def refresh_reports(num_digits, root):
    """Refresh every available workflow and their comparison, without benchmarks."""
    from baseline import report as baseline_report
    from rsa_estimator.pipeline import report

    estimation = (root / str(num_digits) / "config.pickle").is_file()
    baseline = (root / f"{num_digits}_baseline" / "config.pickle").is_file()
    if estimation:
        report.runner_build_report(num_digits, root)
    if baseline:
        baseline_report.runner_build_report(num_digits, root)
    if estimation and baseline:
        from rsa_estimator.report_comparison import runner_build_report

        runner_build_report(num_digits, root)


@logged_step("12_compute_las_timings", baseline=False)
def run_compute_las_timings(
    num_digits, path_workdir_root=None, *, workflow="estimation"
):
    from baseline.config_baseline import load_config_for_runners as load_baseline
    from rsa_estimator.pipeline.candidates import (
        load_candidate_config,
        load_candidate_selection,
    )
    from rsa_estimator.pipeline.config_pipeline import load_config_for_runners

    if workflow not in ("estimation", "baseline", "comparison"):
        raise ValueError(f"Unknown timing workflow: {workflow}")
    root = Path(path_workdir_root or os.environ["PATH_WORKDIR"])
    kinds = ("estimation", "baseline") if workflow == "comparison" else (workflow,)
    found = False
    for kind in kinds:
        directory = root / (
            f"{num_digits}_baseline" if kind == "baseline" else str(num_digits)
        )
        if not (directory / "config.pickle").is_file():
            LOGGER.warning("Skipping %s: no saved configuration at %s", kind, directory)
            continue
        found = True
        config = (load_baseline if kind == "baseline" else load_config_for_runners)(
            num_digits, root
        )
        index = Path(config.workdir) / "candidate_comparison.json"
        if kind == "estimation" and index.is_file():
            records = load_candidate_selection(config)["candidates"]
            for record in records:
                LOGGER.info("Computing LAS timings for candidate %s", record["id"])
                compute_saved_config(load_candidate_config(config, record))
        else:
            compute_saved_config(config)
    if not found:
        raise FileNotFoundError("No saved configuration for this size")
    refresh_reports(num_digits, root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("num_digits", type=int)
    parser.add_argument(
        "--workflow",
        choices=("estimation", "baseline", "comparison"),
        default="estimation",
    )
    args = parser.parse_args(argv)
    try:
        run_compute_las_timings(args.num_digits, workflow=args.workflow)
    except (OSError, ValueError) as exc:
        print(f"Cannot compute LAS timings: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
