from types import SimpleNamespace

import pytest

from rsa_estimator.pipeline.report import compile_report, load_timings_estimator


def test_timings_select_latest_success_and_sum_substeps(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()

    def write(step, date, message):
        (logs / f"{step}_{date}_unique.log").write_text(
            f"2026-10-22 12:00:00,000 - rsa_estimator - INFO - {message}\n"
        )

    write(
        "01_reduced_polyselect",
        "20261020",
        "Completed 01_reduced_polyselect in 99.000 seconds",
    )
    write(
        "01_reduced_polyselect",
        "20261021",
        "Completed 01_reduced_polyselect in 10.250 seconds",
    )
    write(
        "01_reduced_polyselect",
        "20261022",
        "Failed 01_reduced_polyselect after 2.000 seconds",
    )
    write(
        "02_estimation_lognorm",
        "20261021",
        "Completed 02_estimation_lognorm in 1.250 seconds",
    )
    write(
        "03_estimation_alpha",
        "20261021",
        "Completed 03_estimation_alpha in 2.750 seconds",
    )
    write(
        "05_las_duplicate_removal",
        "20261021",
        "Completed 05_las_duplicate_removal in 20.000 seconds",
    )
    write(
        "06_las_two_sided", "20261021", "Completed 06_las_two_sided in 30.000 seconds"
    )
    write("09_linalg", "20261021", "Starting 09_linalg for NUM_DIGITS=250")
    timings = load_timings_estimator(SimpleNamespace(workdir=tmp_path))
    assert timings == {
        "Polyselect": 10.25,
        "Estimation": 4,
        "Forging": None,
        "LAS": 50,
        "Filtering": None,
        "Linalg": None,
    }

    report = compile_report(
        {
            "estimation": {"estimation_lognorm": 10, "estimation_alpha": -2},
            "forging": {"lognorm": 11, "alpha": -3},
            "las": {"avg_relations": 50, "total_estimated_unique_relations": 1000},
            "linalg": {"shape": [100, 90], "density": 12},
        },
        timings,
    )
    assert "## Estimator timings" in report
    assert "| Polyselect | 10.250 |" in report
    assert "| Estimation | 4.000 |" in report
    assert "| Linalg | - |" in report


def test_missing_logs_are_not_reported_as_zero(tmp_path):
    timings = load_timings_estimator(SimpleNamespace(workdir=tmp_path))
    assert all(value is None for value in timings.values())


def test_baseline_report_uses_own_manifests_and_logs(tmp_path, monkeypatch):
    import json
    from baseline import report

    config = SimpleNamespace(workdir=tmp_path)
    for label, values in {
        "score": {"lognorm": 10, "alpha": -2},
        "las": {"avg_relations": 20, "total_estimated_unique_relations": 500},
        "linalg": {
            "shape": [100, 90],
            "density": 12,
            "timings_rusage": {"wct_time": 40, "cpu_time": 160},
        },
    }.items():
        path = tmp_path / f"{label}.manifest"
        path.write_text(json.dumps(values))
        setattr(config, f"path_manifest_{label}", path)
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "06_baseline_linalg_20261022_unique.log").write_text(
        "2026-10-22 12:00:00,000 - rsa_estimator - INFO - "
        "Completed 06_baseline_linalg in 45.000 seconds\n"
    )
    monkeypatch.setattr(report, "load_config_for_runners", lambda *_: config)
    report.runner_build_report.__wrapped__(250, tmp_path)
    result = (tmp_path / "report/report.md").read_text()
    assert "## Reference polynomial properties" in result
    assert "| Lognorm | 10 |" in result
    assert "| Wall-clock | 40 |" in result
    assert "| Linalg (full BWC) | 45.000 |" in result
    assert "| LAS | - |" in result
    assert "Forged" not in result


def test_comparison_loads_both_workdirs(tmp_path, monkeypatch):
    import json
    from rsa_estimator import report_comparison as comparison

    pipeline = SimpleNamespace(workdir=tmp_path / "250", num_digits=250)
    baseline = SimpleNamespace(workdir=tmp_path / "250_baseline", num_digits=250)
    for config, manifests in (
        (
            pipeline,
            {
                "polyselect": {},
                "estimation": {"estimation_lognorm": 9, "estimation_alpha": -1},
                "forging": {"lognorm": 10, "alpha": -2},
                "filtering": {},
                "las": {"avg_relations": 50, "total_estimated_unique_relations": 1000},
                "linalg": {"shape": [100, 90], "density": 12},
            },
        ),
        (
            baseline,
            {
                "score": {"lognorm": 11, "alpha": -3},
                "las": {"avg_relations": 40, "total_estimated_unique_relations": 800},
                "linalg": {
                    "shape": [110, 95],
                    "density": 13,
                    "timings_rusage": {"wct_time": 100, "cpu_time": 400},
                },
            },
        ),
    ):
        config.workdir.mkdir()
        for label, data in manifests.items():
            path = config.workdir / f"{label}.manifest"
            path.write_text(json.dumps(data))
            setattr(config, f"path_manifest_{label}", path)
    monkeypatch.setattr(
        comparison.pipeline_report, "load_config_for_runners", lambda *_: pipeline
    )

    def load_baseline(digits, root):
        assert digits == 250
        assert root == tmp_path
        return baseline

    monkeypatch.setattr(
        comparison.baseline_report, "load_config_for_runners", load_baseline
    )
    comparison.runner_build_report.__wrapped__(250, tmp_path)
    report = (tmp_path / "250_comparison/report.md").read_text()
    assert "| Relations per special-q | 50 | 40 |" in report
    assert "| Matrix rows | 100 | 110 |" in report
    assert "| Linalg | - | - |" in report
    assert "## Pipeline details" in report
    assert "## Baseline details" in report
    assert "### Full BWC timings" in report
    assert "different workloads" in report


def test_optional_published_results(tmp_path, monkeypatch):
    import json
    from rsa_estimator.theory_data import load_theory_data
    from rsa_estimator.report_comparison import compile_comparison

    monkeypatch.setenv("PATH_THEORY_DATA", str(tmp_path))
    assert load_theory_data(250) is None
    theory = {
        "lognorm": 66.18,
        "alpha": -8.48,
        "E-score": 57.71,
        "nrels_nodup/sq": 19.6,
        "total nrels_nodup": 6011911051,
        "nrows": 282000000,
        "density": 200,
    }
    (tmp_path / "250.json").write_text(json.dumps(theory))
    assert load_theory_data(250) == theory
    assert load_theory_data(251) is None
    pipeline = {
        "estimation": {"estimation_lognorm": 10, "estimation_alpha": -2},
        "forging": {"lognorm": 11, "alpha": -3},
        "las": {"avg_relations": 50, "total_estimated_unique_relations": 1000},
        "linalg": {"shape": [100, 90], "density": 12},
    }
    baseline = {**pipeline, "score": {"lognorm": 12, "alpha": -4}}
    assert "Published" not in compile_report(pipeline)
    assert "Published" not in compile_comparison(251, pipeline, baseline, {}, {})
    for data, is_baseline in ((pipeline, False), (baseline, True)):
        report = compile_report(data, baseline=is_baseline, theory=theory)
        assert "| E-score | 8 | 57.71 |" in report
        assert "| Matrix columns | 90 | - |" in report
        assert "| Relations per special-q | 50 | 19.6 |" in report
    comparison = compile_comparison(250, pipeline, baseline, {}, {}, theory=theory)
    assert "| E-score | 8 | 8 | 57.71 |" in comparison
    assert "| Matrix columns | 90 | 90 | - |" in comparison


@pytest.mark.parametrize("saved_selection", [False, True])
@pytest.mark.parametrize("count", [1, 5])
def test_make_comparison_uses_saved_candidates_without_running_single_pipeline(
    tmp_path,
    saved_selection,
    count,
):
    import subprocess
    from pathlib import Path

    project = Path(__file__).resolve().parents[1]
    work = tmp_path / "work"
    (work / "250").mkdir(parents=True)
    if saved_selection:
        (work / "250/candidate_comparison.json").write_text(
            '{"ranking":"highest","candidates":[]}'
        )
    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "250.json5").write_text("{}")
    baseline = work / "250_baseline"
    (baseline / "las").mkdir(parents=True)
    (baseline / "filtering").mkdir()
    (baseline / "linalg").mkdir()
    for name in (
        "config.pickle",
        "score.manifest",
        "las/las_duplicate_removal.stamp",
        "filtering/filtering.stamp",
        "linalg/linalg.manifest",
    ):
        (baseline / name).touch()
    result = subprocess.run(
        [
            "make",
            "--no-print-directory",
            "-n",
            "-f",
            str(project / "Makefile"),
            "report_comparison",
            "NUM_DIGITS=250",
            f"N_CANDIDATES={count}",
            f"PATH_WORKDIR={work}",
            f"PATH_CONFIGS_BASELINE={configs}",
            "UV_RUN=uv run",
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    commands = result.stdout.splitlines()
    assert len(commands) == 3
    assert commands[0] == "uv run report 250"
    assert commands[1] == "uv run report_baseline 250"
    assert commands[2] == f"N_CANDIDATES={count} uv run report_comparison 250"
