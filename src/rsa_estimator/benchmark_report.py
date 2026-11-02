"""LAS benchmark measurements and extrapolation shared by every report."""

from rsa_estimator.theory_data import numeric, report_cell, report_section
from rsa_estimator.time.estimation_las import estimate_total_time_las


def benchmark_metrics(data):
    las = report_section(data, "las")
    statuses = report_section(las, "timing_benchmarks")
    result = {}
    for label, key, metadata in (
        ("Two-sided LAS", "small_sq", "two_sided_metadata"),
        ("One-sided LAS", "one_sided", "one_sided_metadata"),
    ):
        status = report_section(statuses, "two_sided" if key == "small_sq" else key)
        times = report_section(las, f"timings_rusage_{key}")
        relations = report_section(las, f"relations_{key}")
        interval = report_section(las, metadata)
        count = relations.get("n_special_q")
        cpu = times.get("cpu_time")
        wall = times.get("wct_time")
        q0, q1 = interval.get("q0"), interval.get("q1")
        available = status.get("status") not in ("failed", "running", "skipped")
        estimate = None
        if (
            available
            and all(numeric(value) for value in (cpu, count, q0, q1))
            and cpu >= 0
            and count > 0
            and 2 <= q0 < q1
        ):
            estimate = float(estimate_total_time_las(cpu, count, q0, q1))
        result.update(
            {
                f"{label}: status": status.get("status")
                or ("measured" if times else None),
                f"{label}: q interval": (
                    f"{q0}–{q1}" if numeric(q0) and numeric(q1) else None
                ),
                f"{label}: special-q samples": count if available else None,
                f"{label}: sample CPU seconds": cpu if available else None,
                f"{label}: sample wall seconds": wall if available else None,
                f"{label}: estimated interval CPU seconds": estimate,
            }
        )
    return result


def compile_benchmark_table(datasets):
    """Datasets are (column title, manifest sections) pairs."""
    metrics = [benchmark_metrics(data) for _, data in datasets]
    if not metrics:
        return ""
    rows = []
    for label in metrics[0]:
        values = [result[label] for result in metrics]
        cells = [
            f"{value:.3f}"
            if numeric(value) and "seconds" in label
            else report_cell(value)
            for value in values
        ]
        rows.append(f"| {label} | " + " | ".join(cells) + " |")
    failures = []
    for title, data in datasets:
        statuses = report_section(report_section(data, "las"), "timing_benchmarks")
        for stage, status in statuses.items():
            if isinstance(status, dict) and status.get("error"):
                failures.append(f"- {title}, {stage}: {status['error']}")
    return (
        "\n## LAS timing benchmarks\n\n"
        "CPU and wall times measure the sampled run, excluding warm-up. "
        "One-sided times include LAS and finishbatch. Interval CPU estimates "
        "scale sample CPU time by the estimated number of primes in the q interval "
        "divided by the actual number of sampled special-q values. "
        "These are CPU seconds, not predicted elapsed time. Missing data or "
        "interval metadata are shown as a dash.\n\n"
        "| Metric | " + " | ".join(title for title, _ in datasets) + " |\n"
        "| --- |"
        + " ---: |" * len(datasets)
        + "\n"
        + "\n".join(rows)
        + "\n"
        + ("\n" + "\n".join(failures) + "\n" if failures else "")
    )
