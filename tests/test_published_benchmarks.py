import pytest

from rsa_estimator.benchmark_report import (
    benchmark_metrics,
    compile_benchmark_table,
    published_benchmark_metrics,
)
from rsa_estimator.pipeline.report import compile_report
from rsa_estimator.report_comparison import (
    compile_comparison,
    compile_candidates_comparison,
)
from rsa_estimator.time.estimation_las import SECONDS_PER_CORE_YEAR, prime_count


def published_sample():
    return {
        "2-sided_core-sec-per-sq": 2,
        "2-sided_estimated-interval-core-years": 500,
    }


def test_published_estimates_are_used_directly():
    metrics = published_benchmark_metrics(published_sample())
    assert metrics["Two-sided LAS: special-q samples"] is None
    assert metrics["Two-sided LAS: sample CPU seconds"] is None
    assert metrics["Two-sided LAS: sample wall seconds"] is None
    assert metrics["Two-sided LAS: CPU seconds per special-q"] == 2
    assert metrics["Two-sided LAS: q interval"] is None
    assert metrics["Two-sided LAS: estimated interval core-years"] == 500
    assert (
        metrics["Two-sided LAS: estimated interval CPU seconds"]
        == 500 * SECONDS_PER_CORE_YEAR
    )
    assert metrics["One-sided LAS: sample CPU seconds"] is None
    assert metrics["Complete q range: estimated CPU seconds"] is None


@pytest.mark.parametrize(
    "theory",
    [
        {},
        {"lognorm": 10},
        {"2-sided_core-sec-per-sq": None},
        {"2-sided_estimated-interval-core-years": None},
    ],
)
def test_incomplete_published_data_do_not_fail(theory):
    metrics = published_benchmark_metrics(theory)
    assert metrics["Two-sided LAS: CPU seconds per special-q"] is None
    assert metrics["Two-sided LAS: estimated interval CPU seconds"] is None
    assert metrics["Two-sided LAS: estimated interval core-years"] is None
    table = compile_benchmark_table([("Candidate", {})], theory=theory)
    assert "| Metric | Candidate | Published |" in table
    assert "| Two-sided LAS: CPU seconds per special-q | - | - |" in table


def test_per_q_can_be_supplied_without_published_interval():
    metrics = published_benchmark_metrics({"2-sided_core-sec-per-sq": 5})
    assert metrics["Two-sided LAS: CPU seconds per special-q"] == 5
    assert metrics["Two-sided LAS: estimated interval CPU seconds"] is None


def test_experimental_two_sided_total_is_converted_to_core_years():
    assert SECONDS_PER_CORE_YEAR == 31_557_600
    data = {
        "las": {
            "timings_rusage_small_sq": {
                "cpu_time": 2 * SECONDS_PER_CORE_YEAR * 10 / prime_count(100, 1000)
            },
            "relations_small_sq": {"n_special_q": 10},
            "two_sided_metadata": {"q0": 100, "q1": 1000},
        }
    }
    metrics = benchmark_metrics(data)
    assert metrics["Two-sided LAS: estimated interval core-years"] == pytest.approx(2)
    report = compile_benchmark_table([("Candidate", data)], theory=published_sample())
    assert (
        "| Two-sided LAS: estimated interval core-years | 2.000 | 500.000 |" in report
    )


def test_zero_published_core_years_is_preserved():
    metrics = published_benchmark_metrics({"2-sided_estimated-interval-core-years": 0})
    assert metrics["Two-sided LAS: estimated interval core-years"] == 0
    assert metrics["Two-sided LAS: estimated interval CPU seconds"] == 0


def test_published_column_in_single_candidate_and_all_candidate_comparisons():
    data = {
        "las": {
            "timings_rusage_small_sq": {"cpu_time": 40},
            "relations_small_sq": {"n_special_q": 10},
        }
    }
    theory = published_sample()
    single = compile_comparison(240, data, {}, {}, {}, theory=theory)
    multi = compile_candidates_comparison(
        240, [({"id": 1}, data, {})], {}, {}, theory, "highest"
    )
    detailed = compile_report(data, theory=theory)
    assert "| Metric | Pipeline | Baseline | Published |" in single
    assert "| Metric | Candidate 1 | Baseline | Published |" in multi
    for report in (single, multi):
        assert (
            "| Two-sided LAS: CPU seconds per special-q | 4.000 | - | 2.000 |" in report
        )
        assert (
            "| Two-sided LAS: estimated interval core-years | - | - | 500.000 |"
            in report
        )
    assert "| Two-sided LAS: CPU seconds per special-q | 4.000 | 2.000 |" in detailed


def test_absent_theory_does_not_add_published_column():
    assert "Published" not in compile_benchmark_table([("Candidate", {})])
