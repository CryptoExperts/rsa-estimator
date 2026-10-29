import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from rsa_estimator.pipeline import candidates
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline


def make_config(tmp_path):
    config = ConfigPipeline({"allow_erasing_previous_data": True, "num_digits": 250})
    config.set_workdir(tmp_path / "250")
    config.path_cado_polynomial = tmp_path / "reference.poly"
    config.path_cado_polynomial.write_text("reference")
    for path, data in (
        (config.path_manifest_polyselect, {}),
        (
            config.path_manifest_estimation,
            {"estimation_lognorm": 10, "estimation_alpha": -2},
        ),
        (config.path_manifest_forging, {"n_candidates": 3}),
        (config.path_estimation_lognorm, {"estimation_lognorm": 10}),
        (config.path_estimation_alpha, {"estimation_alpha": -2}),
    ):
        path.write_text(json.dumps(data))
    for i in range(3):
        folder = config.path_folder_candidates / str(i)
        folder.mkdir()
        (folder / "forged.poly").write_text(str(i))
    return config


def mock_scores(monkeypatch):
    def load(path):
        value = Path(path).read_text()
        score = 2.2 if value == "reference" else [1, 2, 4][int(value)]
        return SimpleNamespace(
            compute_score=lambda: None,
            stats=SimpleNamespace(MurphyE=score, lognorm=10, alpha=-2, E=8),
        )

    monkeypatch.setattr(candidates, "import_from_cado_file", load)


def test_rank_and_isolate(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    mock_scores(monkeypatch)
    (config.path_folder_candidates / "1/path.json").write_text(
        json.dumps(
            {
                "path_id": 7,
                "path_primes": [2, 3],
                "path_roots": [0, 1],
                "path_alpha": -8,
                "n_candidates_tested": 50,
            }
        )
    )
    ranked = candidates.rank_candidates(config, "reference")
    assert [x["id"] for x in ranked] == [1, 0, 2]
    assert ranked[0]["path_id"] == 7
    assert ranked[0]["n_candidates_tested"] == 50
    assert [x["id"] for x in candidates.rank_candidates(config, "highest")] == [2, 1, 0]
    root = candidates.candidate_root(config, ranked[0])
    isolated = candidates.prepare_candidate(config, ranked[0], root)
    assert isolated.path_forged_poly.read_text() == "1"
    assert isolated.path_factor_base != config.path_factor_base
    assert isolated.path_fake_relations != config.path_fake_relations
    assert isolated.path_random_matrix != config.path_random_matrix
    assert not config.path_forged_poly.exists()
    config.n_special_q = 2048
    assert candidates.candidate_root(config, ranked[0]) != root


def test_run_resume_and_report(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    mock_scores(monkeypatch)
    monkeypatch.setattr(candidates, "load_config_for_runners", lambda *_: config)
    monkeypatch.setenv("PATH_THEORY_DATA", str(tmp_path / "no_theory"))
    calls = []

    def run_las(digits, root):
        calls.append(("las", root))
        local = ConfigPipeline.unserialize(root / str(digits))
        local.path_manifest_las.write_text(
            json.dumps({"avg_relations": 5, "total_estimated_unique_relations": 100})
        )

    def run_filter(digits, root):
        calls.append(("filter", root))
        local = ConfigPipeline.unserialize(root / str(digits))
        local.path_manifest_filtering.write_text("{}")

    def run_linalg(digits, root):
        calls.append(("linalg", root))
        local = ConfigPipeline.unserialize(root / str(digits))
        local.path_manifest_linalg.write_text(
            json.dumps({"shape": [100, 90], "density": 12, "total_time": 3})
        )

    monkeypatch.setattr(candidates, "runner_las_duplicate_removal", run_las)
    monkeypatch.setattr(candidates, "runner_filtering", run_filter)
    monkeypatch.setattr(candidates, "runner_linalg", run_linalg)
    candidates.runner_candidates.__wrapped__(250, tmp_path, 2, "highest")
    assert [call[0] for call in calls] == ["las", "filter", "linalg"] * 2
    assert calls[0][1] != calls[3][1]
    report = config.path_report.read_text()
    assert "| 1 | 2 | 4 |" in report
    assert "| 2 | 1 | 2 |" in report
    assert "Shared preparation timings" in report
    candidates.runner_candidates.__wrapped__(250, tmp_path, 2, "highest")
    assert len(calls) == 6
    from rsa_estimator.pipeline import report as pipeline_report
    from rsa_estimator import report_comparison

    monkeypatch.setenv("N_CANDIDATES", "1")
    monkeypatch.setattr(pipeline_report, "load_config_for_runners", lambda *_: config)
    pipeline_report.runner_build_report.__wrapped__(250, tmp_path)
    assert "Candidate comparison" in config.path_report.read_text()
    baseline = SimpleNamespace(workdir=tmp_path / "250_baseline")
    baseline.workdir.mkdir()
    for label, data in {
        "score": {"lognorm": 11, "alpha": -3},
        "las": {"avg_relations": 4, "total_estimated_unique_relations": 80},
        "linalg": {"shape": [110, 95], "density": 13},
    }.items():
        path = baseline.workdir / f"{label}.manifest"
        path.write_text(json.dumps(data))
        setattr(baseline, f"path_manifest_{label}", path)
    monkeypatch.setattr(
        report_comparison.baseline_report,
        "load_config_for_runners",
        lambda *_: baseline,
    )
    theory_dir = tmp_path / "theory"
    theory_dir.mkdir()
    (theory_dir / "250.json").write_text(
        json.dumps(
            {
                "lognorm": 12,
                "alpha": -4,
                "E-score": 8,
                "nrels_nodup/sq": 9,
                "nrows": 120,
            }
        )
    )
    monkeypatch.setenv("PATH_THEORY_DATA", str(theory_dir))
    report_comparison.runner_build_report.__wrapped__(250, tmp_path)
    comparison = (tmp_path / "250_comparison/report.md").read_text()
    assert "Candidate 2 (rank 1)" in comparison
    assert "Candidate 1 (rank 2)" in comparison
    assert "Baseline (reference polynomial)" in comparison
    assert (
        "| Metric | Candidate 2 (rank 1) | Candidate 1 (rank 2) | Baseline (reference polynomial) | Published |"
        in comparison
    )
    assert "| Relations per special-q | 5 | 5 | 4 | 9 |" in comparison
    assert "| Matrix columns | 90 | 90 | 95 | N/A |" in comparison
    assert "| Matrix rows | 100 | 100 | 110 | 120 |" in comparison
    (theory_dir / "250.json").unlink()
    report_comparison.runner_build_report.__wrapped__(250, tmp_path)
    without_theory = (tmp_path / "250_comparison/report.md").read_text()
    assert "Candidate 2 (rank 1)" in without_theory
    assert "Candidate 1 (rank 2)" in without_theory
    assert "Published" not in without_theory
    assert [
        x["id"]
        for x in json.loads((config.workdir / "candidate_comparison.json").read_text())[
            "candidates"
        ]
    ] == [2, 1]


def test_failure_is_not_marked_complete(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    mock_scores(monkeypatch)
    monkeypatch.setattr(candidates, "load_config_for_runners", lambda *_: config)
    monkeypatch.setattr(
        candidates,
        "runner_las_duplicate_removal",
        Mock(side_effect=RuntimeError("failed")),
    )
    with pytest.raises(RuntimeError):
        candidates.runner_candidates.__wrapped__(250, tmp_path, 2, "highest")
    assert not list(config.workdir.rglob("completed.json"))
    assert not (config.workdir / "candidate_comparison.json").exists()
    with pytest.raises(ValueError, match="produced only 3"):
        candidates.runner_candidates.__wrapped__(250, tmp_path, 5, "highest")
