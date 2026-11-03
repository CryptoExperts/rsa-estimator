"""Benchmark saved polynomials without rerunning size-estimation stages."""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from baseline import report as baseline_report
from baseline import steps as baseline_steps
from baseline.config_baseline import load_config_for_runners as load_baseline
from rsa_estimator.logging import logged_step
from rsa_estimator.pipeline import las, report
from rsa_estimator.pipeline.candidates import load_candidate_config
from rsa_estimator.pipeline.config_pipeline import load_config_for_runners
from rsa_estimator.pipeline.manifest import Manifest

LOGGER = logging.getLogger(__name__)


def benchmark_saved_config(config, *, baseline=False, candidate=False, only=None):
    """Keep benchmark failures separate from the size run's status and results."""
    if only not in (None, "one-sided", "two-sided"):
        raise ValueError(f"Unknown timing benchmark: {only}")
    polynomial = Path(
        config.path_cado_polynomial if baseline else config.path_forged_poly
    )
    existing = (
        Manifest.load("las", config.path_manifest_las).dict.get("timing_benchmarks")
        if config.path_manifest_las.exists()
        else None
    )
    statuses = dict(existing) if isinstance(existing, dict) else {}
    status_file = Path(config.workdir) / "timings_status.json"
    runners = baseline_steps if baseline else las
    for name, runner, fields, stamp in (
        (
            "two_sided",
            runners.runner_las_two_sided,
            ("timings_rusage_small_sq", "relations_small_sq", "two_sided_metadata"),
            "las_two_sided.stamp",
        ),
        (
            "one_sided",
            runners.runner_las_one_sided,
            ("timings_rusage_one_sided", "relations_one_sided", "one_sided_metadata"),
            "las_one_sided.stamp",
        ),
    ):
        if only is not None and name.replace("_", "-") != only:
            continue
        statuses[name] = {"status": "running"}
        # Remove only previous measurements for this benchmark. Unique-relation
        # counts and all filtering/linalg results remain intact.
        manifest = (
            Manifest.load("las", config.path_manifest_las)
            if config.path_manifest_las.exists()
            else Manifest("las", config.path_manifest_las)
        )
        for field in fields:
            manifest.dict.pop(field, None)
        manifest.dict["timing_benchmarks"] = statuses
        manifest.dump()
        (Path(config.path_folder_las) / stamp).unlink(missing_ok=True)
        status_file.write_text(json.dumps(statuses, indent=2))
        try:
            if not polynomial.is_file():
                raise FileNotFoundError(f"Saved polynomial is missing: {polynomial}")
            if (
                name == "one_sided"
                and las._large_q_interval(
                    int(getattr(config, "bound_large_sq", 0)),
                    int(config.cado_configs.config_las.qmax),
                )
                is None
            ):
                statuses[name] = {"status": "skipped", "reason": "No large-q interval"}
                LOGGER.info("Skipping one-sided benchmark: no large-q interval")
            else:
                LOGGER.info("Running %s timing benchmark in %s", name, config.workdir)
                kwargs = {"candidate_workdir": config.workdir} if candidate else {}
                runner(config.num_digits, Path(config.workdir).parent, **kwargs)
                statuses[name] = {"status": "completed"}
        except (Exception, SystemExit) as exc:
            if isinstance(exc, SystemExit) and exc.code in (None, 0):
                statuses[name] = {"status": "completed"}
            else:
                statuses[name] = {"status": "failed", "error": str(exc)}
                LOGGER.exception("%s timing benchmark failed; continuing", name)
                # A command may fail after exporting partial measurements.
                manifest = Manifest.load("las", config.path_manifest_las)
                for field in fields:
                    manifest.dict.pop(field, None)
                manifest.dump()
        finally:
            manifest = Manifest.load("las", config.path_manifest_las)
            manifest.dict["timing_benchmarks"] = statuses
            manifest.dump()
            status_file.write_text(json.dumps(statuses, indent=2))
    return statuses


@logged_step("11_timings", baseline=False)
def run_timings(
    num_digits, path_workdir_root=None, *, workflow="estimation", only=None
):
    root = Path(path_workdir_root or os.environ["PATH_WORKDIR"])
    if workflow not in ("estimation", "baseline", "comparison"):
        raise ValueError(f"Unknown timing workflow: {workflow}")
    if only not in (None, "one-sided", "two-sided"):
        raise ValueError(f"Unknown timing benchmark: {only}")
    configurations = {
        "estimation": root / str(num_digits) / "config.pickle",
        "baseline": root / f"{num_digits}_baseline" / "config.pickle",
    }
    selected = ("estimation", "baseline") if workflow == "comparison" else (workflow,)
    found = False
    for kind in selected:
        if not configurations[kind].is_file():
            LOGGER.warning(
                "Skipping %s: no saved config at %s", kind, configurations[kind]
            )
            continue
        found = True
        config = (load_baseline if kind == "baseline" else load_config_for_runners)(
            num_digits, root
        )
        index = Path(config.workdir) / "candidate_comparison.json"
        if kind == "estimation" and index.is_file():
            selection = json.loads(index.read_text())
            LOGGER.info(
                "Benchmarking all %d saved candidates", len(selection["candidates"])
            )
            for record in selection["candidates"]:
                try:
                    candidate_config = load_candidate_config(config, record)
                    benchmark_saved_config(candidate_config, candidate=True, only=only)
                except (OSError, ValueError) as exc:
                    LOGGER.exception(
                        "Cannot benchmark candidate %s: %s; continuing",
                        record["id"],
                        exc,
                    )
        else:
            benchmark_saved_config(config, baseline=kind == "baseline", only=only)
    if not found:
        raise FileNotFoundError("No saved experiment for this size; run sizes first")

    # Rebuild from manifests, preserving all previously collected size results.
    # Also refresh a comparison when the other workflow already exists.
    for kind, builder in (
        ("estimation", report.runner_build_report),
        ("baseline", baseline_report.runner_build_report),
    ):
        if configurations[kind].is_file():
            builder(num_digits, root)
    if all(path.is_file() for path in configurations.values()):
        from rsa_estimator.report_comparison import runner_build_report

        runner_build_report(num_digits, root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("num_digits", type=int)
    parser.add_argument(
        "--workflow",
        choices=("estimation", "baseline", "comparison"),
        default="estimation",
    )
    parser.add_argument(
        "--only",
        choices=("one-sided", "two-sided"),
        help="Run only this LAS benchmark; preserve the other benchmark's results",
    )
    args = parser.parse_args(argv)
    try:
        run_timings(args.num_digits, workflow=args.workflow, only=args.only)
    except (OSError, ValueError) as exc:
        print(f"Timing benchmarks: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
