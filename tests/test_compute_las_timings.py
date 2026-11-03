import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from rsa_estimator import compute_las_timings as command
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline
from rsa_estimator.pipeline.report import compile_report
from rsa_estimator.report_comparison import (
    compile_comparison,
    compile_candidates_comparison,
)
from rsa_estimator.time.estimation_las import (
    compute_las_timing_estimates,
    estimate_total_time_las,
)


def sample_data():
    return {
        "avg_relations": 42,
        "timings_rusage_small_sq": {"cpu_time": 120, "wct_time": 10},
        "relations_small_sq": {"n_special_q": 10},
        "two_sided_metadata": {"q0": 100, "q1": 500},
        "timings_rusage_one_sided": {"cpu_time": 80, "wct_time": 20},
        "relations_one_sided": {"n_special_q": 20},
        "one_sided_metadata": {"q0": 500, "q1": 1000},
        "sieving_range": {"q0": 100, "q1": 1000},
    }


def test_cpu_per_special_q_and_complete_range():
    estimates = compute_las_timing_estimates(sample_data())
    assert estimates["two_sided"]["cpu_seconds_per_sq"] == 12
    assert estimates["one_sided"]["cpu_seconds_per_sq"] == 4
    two = estimate_total_time_las(120, 10, 100, 500)
    one = estimate_total_time_las(80, 20, 500, 1000)
    assert estimates["two_sided"]["estimated_cpu_seconds"] == pytest.approx(two)
    assert estimates["one_sided"]["estimated_cpu_seconds"] == pytest.approx(one)
    assert estimates["total_estimated_cpu_seconds"] == pytest.approx(two + one)


@pytest.mark.parametrize("missing", ["small_sq", "one_sided"])
def test_missing_benchmark_keeps_other_estimate_and_omits_total(missing):
    data = sample_data()
    del data[f"timings_rusage_{missing}"]
    estimates = compute_las_timing_estimates(data)
    stage = "two_sided" if missing == "small_sq" else "one_sided"
    other = "one_sided" if stage == "two_sided" else "two_sided"
    assert estimates[stage]["cpu_seconds_per_sq"] is None
    assert estimates[other]["cpu_seconds_per_sq"] is not None
    assert estimates["total_estimated_cpu_seconds"] is None


@pytest.mark.parametrize("count", [0, -1, None])
def test_invalid_sample_count_is_unavailable(count):
    data = sample_data()
    data["relations_small_sq"]["n_special_q"] = count
    assert compute_las_timing_estimates(data)["two_sided"]["cpu_seconds_per_sq"] is None


def test_failed_benchmark_is_not_used_and_full_two_sided_range_needs_no_one_sided():
    data = sample_data()
    data["timing_benchmarks"] = {"one_sided": {"status": "failed"}}
    assert compute_las_timing_estimates(data)["total_estimated_cpu_seconds"] is None
    data["two_sided_metadata"]["q1"] = 1000
    estimates = compute_las_timing_estimates(data)
    assert (
        estimates["total_estimated_cpu_seconds"]
        == estimates["two_sided"]["estimated_cpu_seconds"]
    )


def make_config(root, data):
    config = ConfigPipeline({"num_digits": 250, "allow_erasing_previous_data": True})
    config.set_workdir(root)
    config.cado_configs = SimpleNamespace(
        config_las=SimpleNamespace(qmin=100, qmax=1000)
    )
    config.bound_large_sq = 500
    if data is not None:
        config.path_manifest_las.write_text(json.dumps(data))
    config.serialize(config.workdir)
    return config


def test_old_manifest_uses_config_bounds_without_replacing_measured_bounds(tmp_path):
    data = sample_data()
    del data["two_sided_metadata"]
    data["one_sided_metadata"]["q0"] = 600
    config = make_config(tmp_path / "250", data)
    result = command.compute_saved_config(config)
    saved = json.loads(config.path_manifest_las.read_text())
    assert saved["avg_relations"] == 42
    assert saved["two_sided_metadata"] == {"q0": 100, "q1": 500}
    assert saved["one_sided_metadata"]["q0"] == 600
    assert saved["timing_estimates"] == result
    assert result["total_estimated_cpu_seconds"] is None  # Gap in measured intervals.


def test_missing_las_manifest_is_allowed(tmp_path):
    config = make_config(tmp_path / "250", None)
    result = command.compute_saved_config(config)
    assert result["two_sided"]["cpu_seconds_per_sq"] is None
    assert result["one_sided"]["estimated_cpu_seconds"] is None
    assert not config.path_manifest_las.exists()


def test_command_computes_every_saved_candidate_and_refreshes_reports(
    tmp_path, monkeypatch
):
    config = make_config(tmp_path / "250", None)
    records = []
    candidates = []
    for i, data in enumerate(
        (
            sample_data(),
            {
                "timings_rusage_small_sq": {"cpu_time": 10},
                "relations_small_sq": {"n_special_q": 2},
            },
        )
    ):
        candidate = make_config(config.workdir / "run_candidates" / str(i), data)
        candidates.append(candidate)
        records.append(
            {"id": i, "root": str(candidate.workdir), "workdir": str(candidate.workdir)}
        )
    (config.workdir / "candidate_comparison.json").write_text(
        json.dumps({"ranking": "highest", "candidates": records})
    )
    refresh = Mock()
    monkeypatch.setattr(command, "refresh_reports", refresh)
    command.run_compute_las_timings.__wrapped__(250, tmp_path)
    for candidate in candidates:
        saved = json.loads(candidate.path_manifest_las.read_text())
        assert saved["timing_estimates"]["two_sided"]["cpu_seconds_per_sq"] is not None
    refresh.assert_called_once_with(250, tmp_path)


def test_per_sq_estimates_appear_in_main_and_all_comparison_reports():
    data = {"las": sample_data()}
    reports = [
        compile_report(data),
        compile_comparison(250, data, {}, {}, {}),
        compile_candidates_comparison(
            250, [({"id": 1}, data, {})], {}, {}, None, "highest"
        ),
    ]
    for report in reports:
        assert "Two-sided LAS: CPU seconds per special-q | 12.000" in report
        assert "One-sided LAS: CPU seconds per special-q | 4.000" in report
        assert "Complete q range: estimated CPU seconds" in report


def test_cli_forwards_workflow(monkeypatch):
    runner = Mock()
    monkeypatch.setattr(command, "run_compute_las_timings", runner)
    assert command.main(["240", "--workflow", "comparison"]) == 0
    runner.assert_called_once_with(240, workflow="comparison")
