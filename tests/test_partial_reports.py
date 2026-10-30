import copy
import json
from pathlib import Path

import pytest

from baseline.config_baseline import ConfigBaseline
from baseline import report as baseline_report
from rsa_estimator import report_comparison
from rsa_estimator.pipeline import report as pipeline_report
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline
from rsa_estimator.theory_data import report_metrics


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"forging": None, "las": None, "linalg": None},
        {"forging": {"lognorm": 0}, "las": {}, "linalg": {"shape": []}},
        {"forging": {"E-score": 0}, "linalg": {"shape": [100], "density": None}},
        {"forging": {"alpha": None}, "linalg": {"shape": None}},
    ],
)
def test_partial_metrics_and_detailed_comparisons(data):
    metrics = report_metrics(data)
    assert set(metrics) == set(report_comparison.THEORY_KEYS)
    if data.get("forging", {}) == {"E-score": 0}:
        assert metrics["E-score"] == 0
    result = report_comparison.compile_comparison(
        250, data, {}, {}, {}, theory={"nrows": 120}
    )
    assert "## Pipeline details" in result
    assert "## Baseline details" in result
    assert "Published" in result
    assert "| Alpha | - | - | - |" in result
    assert "None" not in result
    assert "N/A" not in result


def make_saved_configs(tmp_path):
    pipeline = ConfigPipeline({"num_digits": 250, "allow_erasing_previous_data": True})
    pipeline.set_workdir(tmp_path / "250")
    pipeline.serialize(pipeline.workdir)
    baseline = ConfigBaseline({"num_digits": 250, "allow_erasing_previous_data": True})
    baseline.set_workdir(tmp_path / "250_baseline")
    baseline.serialize(baseline.workdir)
    return pipeline, baseline


def test_report_commands_render_missing_manifests_without_computing(
    tmp_path, monkeypatch
):
    pipeline, baseline = make_saved_configs(tmp_path)
    monkeypatch.setenv("PATH_THEORY_DATA", str(tmp_path / "no_theory"))
    pipeline.path_manifest_forging.write_text(
        json.dumps({"lognorm": 0, "alpha": None, "E-score": 7})
    )
    pipeline.path_manifest_linalg.write_text(
        json.dumps({"shape": [123], "density": None})
    )
    baseline.path_manifest_score.write_text(json.dumps({"E-score": 6}))
    baseline.path_manifest_las.write_text(json.dumps({"avg_relations": 0}))
    # Reporting should preserve valid fields in partial files, skip absent files,
    # and tolerate an interrupted manifest write.
    pipeline.path_manifest_estimation.write_text("{unfinished")
    with pytest.raises(FileNotFoundError):
        pipeline_report.load_data_from_manifests(pipeline)  # Computation stays strict.
    with pytest.raises(ValueError):
        pipeline_report.load_manifest(pipeline, "estimation")
    pipeline_report.runner_build_report.__wrapped__(250, tmp_path)
    baseline_report.runner_build_report.__wrapped__(250, tmp_path)
    report_comparison.runner_build_report.__wrapped__(250, tmp_path)
    assert pipeline.path_report.exists()
    assert baseline.path_report.exists()
    comparison = (tmp_path / "250_comparison/report.md").read_text()
    assert "| Lognorm | 0 | - |" in comparison
    assert "| E-score | 7 | 6 |" in comparison
    assert "| Relations per special-q | - | 0 |" in comparison
    assert "| Matrix rows | 123 | - |" in comparison
    assert "| Matrix columns | - | - |" in comparison
    assert "None" not in comparison


def test_saved_candidates_report_missing_manifests_independently(tmp_path, monkeypatch):
    pipeline, baseline = make_saved_configs(tmp_path)
    monkeypatch.setenv("PATH_THEORY_DATA", str(tmp_path / "theory"))
    (tmp_path / "theory").mkdir()
    (tmp_path / "theory/250.json").write_text(json.dumps({"nrows": 120}))
    baseline.path_manifest_score.write_text(json.dumps({"lognorm": 11}))
    records = []
    for identifier in (1, 2):
        candidate = copy.deepcopy(pipeline)
        candidate.set_candidate_workdir(
            pipeline.workdir / "run_candidates" / f"candidate_{identifier}"
        )
        candidate.serialize(candidate.workdir)
        if identifier == 1:
            candidate.path_manifest_forging.write_text(
                json.dumps({"alpha": -8, "E-score": 0})
            )
            candidate.path_manifest_linalg.write_text(json.dumps({"shape": [100]}))
        records.append(
            {
                "id": identifier,
                "root": str(candidate.workdir),
                "workdir": str(candidate.workdir),
                "status": "completed",
            }
        )
    (pipeline.workdir / "candidate_comparison.json").write_text(
        json.dumps({"ranking": "highest", "candidates": records})
    )
    pipeline_report.runner_build_report.__wrapped__(250, tmp_path)
    report_comparison.runner_build_report.__wrapped__(250, tmp_path)
    comparison = (tmp_path / "250_comparison/report.md").read_text()
    assert (
        "| Metric | Candidate 1 (rank 1) | Candidate 2 (rank 2) | Baseline (reference polynomial) | Published |"
        in comparison
    )
    assert "| Matrix rows | 100 | - | - | 120 |" in comparison
    assert "| Lognorm | - | - | 11 | - |" in comparison
    assert "| E-score | 0 | - | - | - |" in comparison
    assert "None" not in comparison
    for record in records:
        assert (Path(record["workdir"]) / "07_report/report.md").exists()


def test_null_bwc_fields_and_independent_matrix_dimensions():
    result = report_comparison.compile_comparison(
        250,
        {
            "forging": {"E-score": 0},
            "las": {"avg_relations": None},
            "linalg": {"shape": [None, 8], "density": 0},
        },
        {
            "score": {"alpha": None},
            "linalg": {"timings_rusage": None},
        },
        None,
        None,
        theory={},
    )
    assert "| E-score | 0 | - | - |" in result
    assert "| Matrix columns | 8 | - | - |" in result
    assert "| Matrix density | 0 | - | - |" in result
    assert "| Wall-clock | - |" in result
    assert "| CPU | - |" in result
    assert "None" not in result


def test_both_reports_with_all_manifests_missing(tmp_path, monkeypatch):
    pipeline, baseline = make_saved_configs(tmp_path)
    monkeypatch.setenv("PATH_THEORY_DATA", str(tmp_path / "no_theory"))
    pipeline_report.runner_build_report.__wrapped__(250, tmp_path)
    baseline_report.runner_build_report.__wrapped__(250, tmp_path)
    report_comparison.runner_build_report.__wrapped__(250, tmp_path)
    assert "| Lognorm | - | - |" in (tmp_path / "250_comparison/report.md").read_text()
    assert "| Lognorm | - | - |" in pipeline.path_report.read_text()
    assert "| Lognorm | - |" in baseline.path_report.read_text()
