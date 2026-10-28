"""Compare pipeline estimates and reference-polynomial baseline results."""

import json
import os
from pathlib import Path

from baseline import report as baseline_report
from rsa_estimator.logging import logged_step
from rsa_estimator.pipeline import report as pipeline_report
from rsa_estimator.theory_data import THEORY_KEYS, load_theory_data


def compile_comparison(
    num_digits, pipeline, baseline, pipeline_timings, baseline_timings, theory=None
):
    """Combine comparable metrics and the two existing detailed report templates."""
    forged, reference = pipeline["forging"], baseline["score"]
    rows = [
        ("Lognorm", forged["lognorm"], reference["lognorm"]),
        ("Alpha", forged["alpha"], reference["alpha"]),
        (
            "E-score",
            forged["lognorm"] + forged["alpha"],
            reference["lognorm"] + reference["alpha"],
        ),
        (
            "Relations per special-q",
            pipeline["las"]["avg_relations"],
            baseline["las"]["avg_relations"],
        ),
        (
            "Estimated unique relations",
            pipeline["las"]["total_estimated_unique_relations"],
            baseline["las"]["total_estimated_unique_relations"],
        ),
        ("Matrix rows", pipeline["linalg"]["shape"][0], baseline["linalg"]["shape"][0]),
        (
            "Matrix columns",
            pipeline["linalg"]["shape"][1],
            baseline["linalg"]["shape"][1],
        ),
        (
            "Matrix density",
            pipeline["linalg"]["density"],
            baseline["linalg"]["density"],
        ),
    ]
    header = (
        "| Metric | Pipeline (forged polynomial) | Baseline (reference polynomial) |"
    )
    separator = "| --- | ---: | ---: |"
    if theory is not None:
        header += " Published |"
        separator += " ---: |"
    table_rows = []
    for label, left, right in rows:
        row = f"| {label} | {left} | {right} |"
        if theory is not None:
            value = theory.get(THEORY_KEYS[label])
            row += f" {value if value is not None else 'N/A'} |"
        table_rows.append(row)
    table = "\n".join(table_rows)
    timings = []
    for label, left_key, right_key in (
        ("Polyselect", "Polyselect", None),
        ("Estimation", "Estimation", None),
        ("Forging", "Forging", None),
        ("Reference scoring", None, "Polynomial scoring"),
        ("LAS", "LAS", "LAS"),
        ("Filtering", "Filtering", "Filtering"),
        ("Linalg", "Linalg", "Linalg (full BWC)"),
    ):
        left, right = pipeline_timings.get(left_key), baseline_timings.get(right_key)
        timings.append(
            f"| {label} | {format_seconds(left)} | {format_seconds(right)} |"
        )
    timing_table = "\n".join(timings)
    details = []
    for title, data, times, is_baseline in (
        ("Pipeline details", pipeline, pipeline_timings, False),
        ("Baseline details", baseline, baseline_timings, True),
    ):
        report = pipeline_report.compile_report(
            data, times, baseline=is_baseline, theory=theory
        )
        # Nest the existing level-two sections under the details heading.
        report = "\n".join(
            "#" + line if line.startswith("## ") else line
            for line in report.splitlines()
        )
        details.append(f"## {title}\n\n{report}\n")
    return f"""# Pipeline / baseline comparison - {num_digits} digits

## Results

{header}
{separator}
{table}

## Estimator timings

Wall-clock seconds from the latest successful execution of each substep.
LAS sums available duplicate-removal and timing benchmarks; the two runs may
include different substeps. N/A means unavailable or not applicable.
Pipeline linalg benchmarks a matrix block; baseline linalg runs full BWC.
Their durations therefore measure different workloads.

| Step | Pipeline (seconds) | Baseline (seconds) |
| --- | ---: | ---: |
{timing_table}

""" + "\n".join(details)


def format_seconds(value):
    return "N/A" if value is None else f"{value:.3f}"


@logged_step("10_report_comparison", baseline=False)
def runner_build_report(num_digits=None, path_workdir_root=None):
    pipeline = pipeline_report.load_config_for_runners(num_digits, path_workdir_root)
    # Both saved configurations must correspond to the same digit count and root.
    digits = pipeline.num_digits
    root = Path(pipeline.workdir).parent
    baseline = baseline_report.load_config_for_runners(digits, root)
    index = Path(pipeline.workdir) / "candidate_comparison.json"
    if index.exists() and os.environ.get("N_CANDIDATES") != "1":
        selection = json.loads(index.read_text())
        sections = []
        for rank, record in enumerate(selection["candidates"], 1):
            candidate = type(pipeline).unserialize(Path(record["root"]) / str(digits))
            section = compile_comparison(
                digits,
                pipeline_report.load_data_from_manifests(candidate),
                baseline_report.load_data_from_manifests(baseline),
                pipeline_report.load_timings_estimator(candidate),
                baseline_report.load_timings_estimator(
                    baseline, baseline_report.BASELINE_STEPS
                ),
                theory=load_theory_data(digits),
            )
            section = "\n".join(
                "##" + line if line.startswith("#") else line
                for line in section.splitlines()
            )
            sections.append(f"## Candidate {record['id']} (rank {rank})\n\n{section}")
        result = (
            f"# Candidates / baseline comparison — {digits} digits\n\n"
            + "\n\n".join(sections)
        )
    else:
        result = compile_comparison(
            digits,
            pipeline_report.load_data_from_manifests(pipeline),
            baseline_report.load_data_from_manifests(baseline),
            pipeline_report.load_timings_estimator(pipeline),
            baseline_report.load_timings_estimator(
                baseline, baseline_report.BASELINE_STEPS
            ),
            theory=load_theory_data(digits),
        )
    path = root / f"{digits}_comparison" / "report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result, encoding="utf-8")
