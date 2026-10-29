"""Compare pipeline estimates and reference-polynomial baseline results."""

import json
import logging
from pathlib import Path

from baseline import report as baseline_report
from rsa_estimator.logging import logged_step
from rsa_estimator.pipeline import report as pipeline_report
from rsa_estimator.pipeline.candidates import (
    load_candidate_results,
    load_candidate_config,
    compile_failed_candidate_report,
    candidate_failed,
    candidate_timings,
)
from rsa_estimator.theory_data import THEORY_KEYS, load_theory_data, report_metrics

LOGGER = logging.getLogger(__name__)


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


def compile_candidates_comparison(
    digits, candidates, baseline, baseline_timings, theory, ranking
):
    """Compare all selected candidates in one table, followed by their details."""
    if not candidates:
        raise ValueError("The saved candidate selection is empty")
    columns = [
        f"Candidate {record['id']} (rank {rank})"
        for rank, (record, _, _) in enumerate(candidates, 1)
    ]
    metrics = [report_metrics(data) for _, data, _ in candidates]
    metrics.append(report_metrics(baseline, baseline=True))
    columns.append("Baseline (reference polynomial)")
    if theory is not None:
        columns.append("Published")
    header = "| Metric | " + " | ".join(columns) + " |"
    separator = "| --- |" + " ---: |" * len(columns)
    rows = []
    for label in THEORY_KEYS:
        values = [result[label] for result in metrics]
        if theory is not None:
            values.append(theory.get(THEORY_KEYS[label]))
        rows.append(
            f"| {label} | "
            + " | ".join("N/A" if value is None else str(value) for value in values)
            + " |"
        )
    statuses = [record.get("status", "completed") for record, _, _ in candidates] + [
        "completed"
    ]
    if theory is not None:
        statuses.append("N/A")
    rows.insert(0, "| Status | " + " | ".join(statuses) + " |")
    rule = (
        "highest Murphy E"
        if ranking == "highest"
        else "closest Murphy E to the reference polynomial"
    )
    sections = [
        f"# Candidates / baseline comparison — {digits} digits\n\n"
        f"Ranking: {rule}. Comparing {len(candidates)} saved candidates.\n\n"
        "## All candidates\n\n" + "\n".join([header, separator, *rows]) + "\n"
    ]
    for rank, (record, data, timings) in enumerate(candidates, 1):
        if candidate_failed(record):
            sections.append(
                f"## Candidate {record['id']} (rank {rank})\n\n{compile_failed_candidate_report(record)}"
            )
            continue
        section = compile_comparison(
            digits, data, baseline, timings, baseline_timings, theory=theory
        )
        section = "\n".join(
            "##" + line if line.startswith("#") else line
            for line in section.splitlines()
        )
        sections.append(f"## Candidate {record['id']} (rank {rank})\n\n{section}")
    return "\n\n".join(sections) + "\n"


@logged_step("10_report_comparison", baseline=False)
def runner_build_report(num_digits=None, path_workdir_root=None):
    pipeline = pipeline_report.load_config_for_runners(num_digits, path_workdir_root)
    # Both saved configurations must correspond to the same digit count and root.
    digits = pipeline.num_digits
    root = Path(pipeline.workdir).parent
    baseline = baseline_report.load_config_for_runners(digits, root)
    LOGGER.info("Building comparison report for %s digits", digits)
    baseline_data = baseline_report.load_data_from_manifests(baseline)
    baseline_timings = baseline_report.load_timings_estimator(
        baseline, baseline_report.BASELINE_STEPS
    )
    theory = load_theory_data(digits)
    LOGGER.info(
        "Published results: %s",
        "included" if theory is not None else "not available for this digit count",
    )
    index = Path(pipeline.workdir) / "candidate_comparison.json"
    if index.exists():
        selection = json.loads(index.read_text())
        candidates = []
        LOGGER.info(
            "Comparing all %d saved candidates with the baseline",
            len(selection["candidates"]),
        )
        for rank, record in enumerate(selection["candidates"], 1):
            LOGGER.info(
                "Loading candidate %s (%d/%d)",
                record["id"],
                rank,
                len(selection["candidates"]),
            )
            candidate = load_candidate_config(pipeline, record)
            candidates.append(
                (
                    record,
                    load_candidate_results(candidate, record),
                    candidate_timings(candidate, record),
                )
            )
        result = compile_candidates_comparison(
            digits,
            candidates,
            baseline_data,
            baseline_timings,
            theory,
            selection["ranking"],
        )
    else:
        LOGGER.info("Comparing the single pipeline result with the baseline")
        result = compile_comparison(
            digits,
            pipeline_report.load_data_from_manifests(pipeline),
            baseline_data,
            pipeline_report.load_timings_estimator(pipeline),
            baseline_timings,
            theory=theory,
        )
    path = root / f"{digits}_comparison" / "report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result, encoding="utf-8")
    LOGGER.info("Comparison report saved to %s", path)
