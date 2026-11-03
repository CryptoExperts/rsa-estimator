import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from baseline import report as baseline_report
from rsa_estimator import timings
from rsa_estimator.benchmark_report import benchmark_metrics, compile_benchmark_table
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline
from rsa_estimator.pipeline import report
from rsa_estimator.pipeline.manifest import update_manifest
from rsa_estimator.time.estimation_las import estimate_total_time_las


def make_config(root):
    config = ConfigPipeline({"num_digits": 250, "allow_erasing_previous_data": True})
    config.set_workdir(root)
    config.path_forged_poly.write_text("saved polynomial")
    config.cado_configs = SimpleNamespace(config_las=SimpleNamespace(qmax=1000))
    config.bound_large_sq = 500
    config.path_manifest_las.write_text(json.dumps({"avg_relations": 42}))
    return config


def test_all_saved_candidates_continue_after_failure_and_refresh_reports(
    tmp_path, monkeypatch
):
    parent = make_config(tmp_path / "250")
    (parent.workdir / "config.pickle").touch()
    configs = [
        make_config(parent.workdir / "run_candidates" / str(i)) for i in range(2)
    ]
    index = parent.workdir / "candidate_comparison.json"
    selection = {
        "ranking": "highest",
        "candidates": [{"id": i, "status": "completed"} for i in range(2)],
    }
    index.write_text(json.dumps(selection))
    original_index = index.read_text()
    monkeypatch.setattr(timings, "load_config_for_runners", lambda *_: parent)
    monkeypatch.setattr(
        timings, "load_candidate_config", lambda _, record: configs[record["id"]]
    )
    calls = []

    def two_sided(digits, root, *, candidate_workdir):
        config = next(c for c in configs if c.workdir == candidate_workdir)
        calls.append((config.workdir, "two"))
        update_manifest(config, "las", {"timings_rusage_small_sq": {"cpu_time": 12}})
        if config is configs[0]:
            raise RuntimeError("LAS crashed after partial export")

    def one_sided(digits, root, *, candidate_workdir):
        calls.append((candidate_workdir, "one"))

    monkeypatch.setattr(timings.las, "runner_las_two_sided", two_sided)
    monkeypatch.setattr(timings.las, "runner_las_one_sided", one_sided)
    builder = Mock()
    baseline_builder = Mock()
    monkeypatch.setattr(report, "runner_build_report", builder)
    monkeypatch.setattr(baseline_report, "runner_build_report", baseline_builder)
    timings.run_timings.__wrapped__(250, tmp_path)
    assert calls == [(c.workdir, stage) for c in configs for stage in ("two", "one")]
    assert index.read_text() == original_index
    builder.assert_called_once_with(250, tmp_path)
    baseline_builder.assert_not_called()
    first, second = [json.loads(c.path_manifest_las.read_text()) for c in configs]
    assert first["avg_relations"] == second["avg_relations"] == 42
    assert first["timing_benchmarks"]["two_sided"]["status"] == "failed"
    assert "timings_rusage_small_sq" not in first
    assert second["timings_rusage_small_sq"]["cpu_time"] == 12
    assert (
        json.loads((configs[0].workdir / "timings_status.json").read_text())[
            "one_sided"
        ]["status"]
        == "completed"
    )


def test_missing_polynomial_records_failures_without_running_cado(
    tmp_path, monkeypatch
):
    config = make_config(tmp_path / "250")
    config.path_forged_poly.unlink()
    runner = Mock()
    monkeypatch.setattr(timings.las, "runner_las_two_sided", runner)
    monkeypatch.setattr(timings.las, "runner_las_one_sided", runner)
    statuses = timings.benchmark_saved_config(config)
    assert all(status["status"] == "failed" for status in statuses.values())
    runner.assert_not_called()


def test_disabled_one_sided_removes_stale_timing_but_keeps_sizes(tmp_path, monkeypatch):
    config = make_config(tmp_path / "250")
    config.bound_large_sq = 0
    update_manifest(config, "las", {"timings_rusage_one_sided": {"cpu_time": 123}})
    two, one = Mock(), Mock()
    monkeypatch.setattr(timings.las, "runner_las_two_sided", two)
    monkeypatch.setattr(timings.las, "runner_las_one_sided", one)
    statuses = timings.benchmark_saved_config(config)
    assert statuses["one_sided"]["status"] == "skipped"
    one.assert_not_called()
    two.assert_called_once_with(250, tmp_path)
    data = json.loads(config.path_manifest_las.read_text())
    assert data["avg_relations"] == 42
    assert "timings_rusage_one_sided" not in data


def test_one_sided_only_preserves_two_sided_measurements_status_and_stamp(
    tmp_path, monkeypatch
):
    config = make_config(tmp_path / "250")
    preserved = {
        "timings_rusage_small_sq": {"cpu_time": 123},
        "relations_small_sq": {"n_special_q": 8},
        "two_sided_metadata": {"q0": 100, "q1": 500},
    }
    update_manifest(
        config,
        "las",
        {
            **preserved,
            "timing_benchmarks": {"two_sided": {"status": "completed"}},
        },
    )
    stamp = config.path_folder_las / "las_two_sided.stamp"
    stamp.write_text("preserve")
    two, one = Mock(), Mock()
    monkeypatch.setattr(timings.las, "runner_las_two_sided", two)
    monkeypatch.setattr(timings.las, "runner_las_one_sided", one)
    statuses = timings.benchmark_saved_config(config, only="one-sided")
    two.assert_not_called()
    one.assert_called_once_with(250, tmp_path)
    data = json.loads(config.path_manifest_las.read_text())
    for key, value in preserved.items():
        assert data[key] == value
    assert stamp.read_text() == "preserve"
    assert statuses == {
        "two_sided": {"status": "completed"},
        "one_sided": {"status": "completed"},
    }
    assert data["timing_benchmarks"] == statuses
    assert json.loads((config.workdir / "timings_status.json").read_text()) == statuses


def test_one_sided_only_runs_all_candidates_and_continues_after_failure(
    tmp_path, monkeypatch
):
    parent = make_config(tmp_path / "250")
    (parent.workdir / "config.pickle").touch()
    configs = [
        make_config(parent.workdir / "run_candidates" / str(i)) for i in range(2)
    ]
    (parent.workdir / "candidate_comparison.json").write_text(
        json.dumps(
            {
                "ranking": "highest",
                "candidates": [{"id": i} for i in range(2)],
            }
        )
    )
    monkeypatch.setattr(timings, "load_config_for_runners", lambda *_: parent)
    monkeypatch.setattr(
        timings, "load_candidate_config", lambda _, record: configs[record["id"]]
    )
    two = Mock()
    one = Mock(side_effect=[RuntimeError("failed first candidate"), None])
    builder = Mock()
    monkeypatch.setattr(timings.las, "runner_las_two_sided", two)
    monkeypatch.setattr(timings.las, "runner_las_one_sided", one)
    monkeypatch.setattr(report, "runner_build_report", builder)
    timings.run_timings.__wrapped__(250, tmp_path, only="one-sided")
    two.assert_not_called()
    assert [call.kwargs["candidate_workdir"] for call in one.call_args_list] == [
        c.workdir for c in configs
    ]
    statuses = [
        json.loads(c.path_manifest_las.read_text())["timing_benchmarks"]
        for c in configs
    ]
    assert statuses[0]["one_sided"]["status"] == "failed"
    assert statuses[1]["one_sided"]["status"] == "completed"
    builder.assert_called_once_with(250, tmp_path)


def test_cli_passes_only_selection(monkeypatch):
    runner = Mock()
    monkeypatch.setattr(timings, "run_timings", runner)
    assert timings.main(["240", "--only", "one-sided"]) == 0
    runner.assert_called_once_with(240, workflow="estimation", only="one-sided")


@pytest.mark.parametrize("workflow", ["estimation", "baseline", "comparison"])
def test_no_saved_results_does_not_start_sizes(tmp_path, workflow):
    with pytest.raises(FileNotFoundError, match="run sizes first"):
        timings.run_timings.__wrapped__(250, tmp_path, workflow=workflow)
    assert list(tmp_path.iterdir()) == []


def test_comparison_benchmarks_both_saved_workflows_and_rebuilds_all_reports(
    tmp_path, monkeypatch
):
    from rsa_estimator import report_comparison

    estimation = make_config(tmp_path / "250")
    baseline = make_config(tmp_path / "250_baseline")
    baseline.path_cado_polynomial = baseline.path_forged_poly
    for config in (estimation, baseline):
        (config.workdir / "config.pickle").touch()
    monkeypatch.setattr(timings, "load_config_for_runners", lambda *_: estimation)
    monkeypatch.setattr(timings, "load_baseline", lambda *_: baseline)
    benchmark = Mock()
    monkeypatch.setattr(timings, "benchmark_saved_config", benchmark)
    builders = [Mock(), Mock(), Mock()]
    monkeypatch.setattr(report, "runner_build_report", builders[0])
    monkeypatch.setattr(baseline_report, "runner_build_report", builders[1])
    monkeypatch.setattr(report_comparison, "runner_build_report", builders[2])
    timings.run_timings.__wrapped__(250, tmp_path, workflow="comparison")
    assert [call.args[0] for call in benchmark.call_args_list] == [estimation, baseline]
    assert [call.kwargs for call in benchmark.call_args_list] == [
        {"baseline": False, "only": None},
        {"baseline": True, "only": None},
    ]
    for builder in builders:
        builder.assert_called_once_with(250, tmp_path)


def test_candidate_timing_runners_load_exact_workdir_and_log_there(
    tmp_path, monkeypatch
):
    config = make_config(tmp_path / "250/run_candidates/winner")
    config.serialize(config.workdir)
    two, one = Mock(), Mock()
    monkeypatch.setattr(timings.las, "run_las_two_sided", two)
    monkeypatch.setattr(timings.las, "run_las_one_sided", one)
    timings.las.runner_las_two_sided(250, tmp_path, candidate_workdir=config.workdir)
    timings.las.runner_las_one_sided(250, tmp_path, candidate_workdir=config.workdir)
    assert two.call_args.args[0].workdir == config.workdir
    assert one.call_args.args[0].workdir == config.workdir
    assert len(list((config.workdir / "logs").glob("*las*.log"))) == 2
    assert not (tmp_path / "250/logs").exists()


def test_benchmark_report_uses_actual_sample_and_preserves_missing_values():
    data = {
        "las": {
            "timings_rusage_small_sq": {"cpu_time": 100, "wct_time": 5},
            "relations_small_sq": {"n_special_q": 10},
            "two_sided_metadata": {"q0": 100, "q1": 1000},
            "timing_benchmarks": {
                "one_sided": {"status": "failed", "error": "bad input"}
            },
        }
    }
    metrics = benchmark_metrics(data)
    assert metrics["Two-sided LAS: estimated interval CPU seconds"] == pytest.approx(
        estimate_total_time_las(100, 10, 100, 1000)
    )
    assert metrics["One-sided LAS: estimated interval CPU seconds"] is None
    table = compile_benchmark_table([("Candidate 1", data), ("Baseline", {})])
    assert "| Two-sided LAS: sample CPU seconds | 100.000 | - |" in table
    assert "| One-sided LAS: status | failed | - |" in table
    assert "bad input" in table


@pytest.mark.parametrize("count", [None, 0, -1])
def test_invalid_sample_does_not_extrapolate(count):
    data = {
        "las": {
            "timings_rusage_small_sq": {"cpu_time": 1},
            "relations_small_sq": {"n_special_q": count},
            "two_sided_metadata": {"q0": 100, "q1": 200},
        }
    }
    assert (
        benchmark_metrics(data)["Two-sided LAS: estimated interval CPU seconds"] is None
    )
