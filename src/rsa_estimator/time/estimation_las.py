from numpy import log
from scipy.special import expi

from rsa_estimator.theory_data import numeric, report_section

SECONDS_PER_CORE_YEAR = 365.25 * 24 * 60 * 60


def estimate_total_time_las(cpu_time, n_sq_sieved, q0, q1):
    return cpu_time * prime_count(q0, q1) / n_sq_sieved


def estimate_total_unique_relations(avg, q0, q1):
    return avg * prime_count(q0, q1)


# utils function of prime counting
def prime_count(a, b):
    return expi(log(b)) - expi(log(a))


def compute_las_timing_estimates(data):
    """Derive CPU estimates from available LAS samples; missing values stay None."""
    statuses = report_section(data, "timing_benchmarks")
    results = {}
    for stage, suffix, metadata in (
        ("two_sided", "small_sq", "two_sided_metadata"),
        ("one_sided", "one_sided", "one_sided_metadata"),
    ):
        times = report_section(data, f"timings_rusage_{suffix}")
        sample = report_section(data, f"relations_{suffix}")
        interval = report_section(data, metadata)
        cpu, count = times.get("cpu_time"), sample.get("n_special_q")
        q0, q1 = interval.get("q0"), interval.get("q1")
        available = report_section(statuses, stage).get("status") not in (
            "failed",
            "running",
            "skipped",
        )
        per_sq, total = None, None
        if available and numeric(cpu) and cpu >= 0 and numeric(count) and count > 0:
            per_sq = float(cpu / count)
            if numeric(q0) and numeric(q1) and 2 <= q0 < q1:
                estimate = float(estimate_total_time_las(cpu, count, q0, q1))
                total = estimate if numeric(estimate) else None
        results[stage] = {
            "q0": q0,
            "q1": q1,
            "cpu_seconds_per_sq": per_sq,
            "estimated_cpu_seconds": total,
        }

    # Report a combined total only if measured intervals cover the full range
    # exactly. A missing one-sided benchmark must not yield an understated total.
    full = report_section(data, "sieving_range")
    q0, q1 = full.get("q0"), full.get("q1")
    combined = None
    if numeric(q0) and numeric(q1) and 2 <= q0 < q1:
        intervals = sorted(
            (
                item
                for item in results.values()
                if numeric(item["estimated_cpu_seconds"])
            ),
            key=lambda item: item["q0"],
        )
        cursor, total = q0, 0.0
        for item in intervals:
            if item["q0"] != cursor:
                break
            cursor = item["q1"]
            total += item["estimated_cpu_seconds"]
        else:
            if cursor == q1:
                combined = total
    results["total_estimated_cpu_seconds"] = combined
    return results
