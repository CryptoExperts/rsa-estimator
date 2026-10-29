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

    def run_las(digits, *, candidate_workdir):
        root = candidate_workdir
        calls.append(("las", root))
        local = ConfigPipeline.unserialize(root)
        local.path_manifest_las.write_text(
            json.dumps({"avg_relations": 5, "total_estimated_unique_relations": 100})
        )

    def run_filter(digits, *, candidate_workdir):
        root = candidate_workdir
        calls.append(("filter", root))
        local = ConfigPipeline.unserialize(root)
        local.path_manifest_filtering.write_text("{}")

    def run_linalg(digits, *, candidate_workdir):
        root = candidate_workdir
        calls.append(("linalg", root))
        local = ConfigPipeline.unserialize(root)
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


def test_las_failure_is_recorded_without_completion(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    mock_scores(monkeypatch)
    monkeypatch.setattr(candidates, "load_config_for_runners", lambda *_: config)
    monkeypatch.setattr(
        candidates,
        "runner_las_duplicate_removal",
        Mock(side_effect=RuntimeError("failed")),
    )
    candidates.runner_candidates.__wrapped__(250, tmp_path, 2, "highest")
    assert not list(config.workdir.rglob("completed.json"))
    records = json.loads((config.workdir / "candidate_comparison.json").read_text())[
        "candidates"
    ]
    assert [record["status"] for record in records] == ["las_failed", "las_failed"]
    assert all(Path(record["report"]).exists() for record in records)
    with pytest.raises(ValueError, match="produced only 3"):
        candidates.runner_candidates.__wrapped__(250, tmp_path, 5, "highest")


@pytest.mark.parametrize("all_failed", [False, True])
@pytest.mark.parametrize("failure_type", ["purge_error", "negative_excess"])
def test_purge_failure_continues_and_reports_partial_results(
    tmp_path, monkeypatch, all_failed, failure_type
):
    from rsa_estimator.cado.commands import PurgeError
    from rsa_estimator.parsing.parse_purge import NegativeExcess
    from rsa_estimator.report_comparison import compile_candidates_comparison

    config = make_config(tmp_path)
    mock_scores(monkeypatch)
    monkeypatch.setattr(candidates, "load_config_for_runners", lambda *_: config)
    monkeypatch.setenv("PATH_THEORY_DATA", str(tmp_path / "no_theory"))
    fail = {"enabled": True}
    las_calls, filter_calls, linalg_calls = [], [], []

    def local_config(digits, root):
        return ConfigPipeline.unserialize(root)

    def run_las(digits, *, candidate_workdir):
        root = candidate_workdir
        local = local_config(digits, root)
        identifier = int(local.path_forged_poly.read_text())
        las_calls.append(identifier)
        local.path_manifest_las.write_text(
            json.dumps({"avg_relations": 5, "total_estimated_unique_relations": 100})
        )

    def run_filter(digits, *, candidate_workdir):
        root = candidate_workdir
        local = local_config(digits, root)
        identifier = int(local.path_forged_poly.read_text())
        filter_calls.append(identifier)
        local.path_manifest_filtering.write_text(json.dumps({"excess": -3}))
        if fail["enabled"] and (identifier == 2 or all_failed):
            # Reports must never show stale matrix results from a failed attempt.
            local.path_manifest_linalg.write_text(
                json.dumps({"shape": [999, 999], "density": 999})
            )
            if failure_type == "purge_error":
                raise PurgeError(ValueError("purge failed"))
            raise NegativeExcess("negative excess: -3")

    def run_linalg(digits, *, candidate_workdir):
        root = candidate_workdir
        local = local_config(digits, root)
        linalg_calls.append(int(local.path_forged_poly.read_text()))
        local.path_manifest_linalg.write_text(
            json.dumps({"shape": [100, 90], "density": 12})
        )

    monkeypatch.setattr(candidates, "runner_las_duplicate_removal", run_las)
    monkeypatch.setattr(candidates, "runner_filtering", run_filter)
    monkeypatch.setattr(candidates, "runner_linalg", run_linalg)
    candidates.runner_candidates.__wrapped__(250, tmp_path, 3, "highest")
    selection = json.loads((config.workdir / "candidate_comparison.json").read_text())
    records = selection["candidates"]
    assert filter_calls == [2, 1, 0]
    assert linalg_calls == ([] if all_failed else [1, 0])
    assert [record["id"] for record in records] == [2, 1, 0]
    assert records[0]["status"] == "purge_failed"
    assert "Purge failed" in config.path_report.read_text()
    assert "| 999 |" not in config.path_report.read_text()
    for record in records:
        assert (Path(record["root"]) / "completed.json").exists() == (
            record["status"] == "completed"
        )

    partial = []
    for record in records:
        local = local_config(250, Path(record["root"]))
        partial.append((record, candidates.load_candidate_results(local, record), {}))
    comparison = compile_candidates_comparison(
        250,
        partial,
        {
            "score": {"lognorm": 11, "alpha": -3},
            "las": {"avg_relations": 4, "total_estimated_unique_relations": 80},
            "linalg": {"shape": [110, 95], "density": 13},
        },
        {},
        {"nrows": 120},
        "highest",
    )
    assert "purge_failed" in comparison
    assert "| 999 |" not in comparison
    assert "| Matrix rows | N/A |" in comparison
    assert "Published" in comparison
    assert "Purge failed" in comparison
    assert "Candidate 0 (rank 3)" in comparison

    # Failed candidates are retried; successful candidates reuse their completion marker.
    fail["enabled"] = False
    candidates.runner_candidates.__wrapped__(250, tmp_path, 3, "highest")
    assert las_calls == ([2, 1, 0, 2, 1, 0] if all_failed else [2, 1, 0, 2])
    retried = json.loads((config.workdir / "candidate_comparison.json").read_text())
    assert all(record["status"] == "completed" for record in retried["candidates"])
    assert "purge_failed" not in config.path_report.read_text()


@pytest.mark.parametrize("failed_stage", ["las", "filtering", "linalg"])
@pytest.mark.parametrize("exception_type", [RuntimeError, SystemExit])
def test_any_stage_failure_continues_and_writes_each_report(
    tmp_path, monkeypatch, failed_stage, exception_type
):
    from rsa_estimator.report_comparison import compile_candidates_comparison

    config = make_config(tmp_path)
    mock_scores(monkeypatch)
    monkeypatch.setattr(candidates, "load_config_for_runners", lambda *_: config)
    theory = tmp_path / "theory"
    theory.mkdir()
    (theory / "250.json").write_text(json.dumps({"nrows": 120}))
    monkeypatch.setenv("PATH_THEORY_DATA", str(theory))
    events = []
    previous_report_checked = []

    def runner(stage):
        def run(digits, *, candidate_workdir):
            root = candidate_workdir
            local = ConfigPipeline.unserialize(root)
            identifier = int(local.path_forged_poly.read_text())
            if identifier == 1 and stage == "las":
                # The first report must already exist before the second candidate starts.
                reports = list(
                    (config.workdir / "run_candidates").glob("*/07_report/report.md")
                )
                assert len(reports) == 1
                assert f"{failed_stage}_failed" in reports[0].read_text()
                previous_report_checked.append(True)
            events.append((identifier, stage))
            if stage == "las":
                local.path_manifest_las.write_text(
                    json.dumps(
                        {"avg_relations": 5, "total_estimated_unique_relations": 100}
                    )
                )
            elif stage == "filtering":
                local.path_manifest_filtering.write_text("{}")
            else:
                local.path_manifest_linalg.write_text(
                    json.dumps({"shape": [100, 90], "density": 12, "total_time": 3})
                )
            if identifier == 2 and stage == failed_stage:
                # Partial current results are allowed; stale downstream results are not.
                if stage == "las":
                    local.path_manifest_las.write_text("{unfinished")
                for later_stage in candidates.STAGES[
                    candidates.STAGES.index(stage) + 1 :
                ]:
                    getattr(local, f"path_manifest_{later_stage}").write_text(
                        json.dumps({"shape": [999, 999], "density": 999})
                    )
                if stage == "linalg":
                    local.path_manifest_linalg.write_text(
                        json.dumps(
                            {"shape": [100, 90], "density": 12, "total_time": 999}
                        )
                    )
                raise exception_type("stage failed")

        return run

    monkeypatch.setattr(candidates, "runner_las_duplicate_removal", runner("las"))
    monkeypatch.setattr(candidates, "runner_filtering", runner("filtering"))
    monkeypatch.setattr(candidates, "runner_linalg", runner("linalg"))
    candidates.runner_candidates.__wrapped__(250, tmp_path, 3, "highest")
    records = json.loads((config.workdir / "candidate_comparison.json").read_text())[
        "candidates"
    ]
    assert records[0]["status"] == f"{failed_stage}_failed"
    assert records[0]["completed_steps"] == list(
        candidates.STAGES[: candidates.STAGES.index(failed_stage)]
    )
    assert [record["status"] for record in records[1:]] == ["completed", "completed"]
    assert previous_report_checked == [True]
    assert [stage for identifier, stage in events if identifier == 2] == list(
        candidates.STAGES[: candidates.STAGES.index(failed_stage) + 1]
    )
    assert (0, "linalg") in events
    for record in records:
        root = Path(record["root"])
        assert (root / "status.json").exists()
        assert Path(record["report"]).exists()
        assert record["status"] in Path(record["report"]).read_text()
        assert (root / "completed.json").exists() == (record["status"] == "completed")
    failed = records[0]
    assert exception_type.__name__ in Path(failed["traceback"]).read_text()
    assert "| 999 |" not in config.path_report.read_text()
    partial = []
    for record in records:
        local = ConfigPipeline.unserialize(Path(record["workdir"]))
        partial.append(
            (
                record,
                candidates.load_candidate_results(local, record),
                candidates.candidate_timings(local, record),
            )
        )
    comparison = compile_candidates_comparison(
        250,
        partial,
        {
            "score": {"lognorm": 11, "alpha": -3},
            "las": {"avg_relations": 4, "total_estimated_unique_relations": 80},
            "linalg": {"shape": [110, 95], "density": 13},
        },
        {},
        {"nrows": 120},
        "highest",
    )
    assert f"{failed_stage}_failed" in comparison
    assert "| 999 |" not in comparison
    assert "Published" in comparison
    assert "Candidate 0 (rank 3)" in comparison


def test_user_interrupt_still_stops_candidate_batch(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    mock_scores(monkeypatch)
    monkeypatch.setattr(candidates, "load_config_for_runners", lambda *_: config)
    monkeypatch.setattr(
        candidates, "runner_las_duplicate_removal", Mock(side_effect=KeyboardInterrupt)
    )
    with pytest.raises(KeyboardInterrupt):
        candidates.runner_candidates.__wrapped__(250, tmp_path, 2, "highest")


def test_candidate_layout_keeps_common_inputs_only_at_top_level(tmp_path, monkeypatch):
    from rsa_estimator.pipeline.config_pipeline import load_config_for_runners
    from rsa_estimator.pipeline import las
    from rsa_estimator.logging import get_cado_log_directories

    common = make_config(tmp_path)
    common.serialize(common.workdir)
    mock_scores(monkeypatch)
    candidate = candidates.rank_candidates(common, "highest")[0]
    root = candidates.candidate_root(common, candidate)
    isolated = candidates.prepare_candidate(common, candidate, root)
    assert root.parent == common.workdir / "run_candidates"
    assert isolated.workdir == root
    assert isolated.shared_workdir == common.workdir
    assert isolated.path_polyselect_csv == common.path_polyselect_csv
    assert isolated.path_manifest_polyselect == common.path_manifest_polyselect
    assert isolated.path_estimation_lognorm == common.path_estimation_lognorm
    assert isolated.path_manifest_estimation == common.path_manifest_estimation
    assert isolated.path_forged_poly == root / "forged.poly"
    assert isolated.path_manifest_forging == root / "candidate.manifest"
    assert isolated.path_report == root / "07_report/report.md"
    assert not any(
        (root / name).exists()
        for name in ("250", "01_polyselect", "02_estimations", "03_forging")
    )
    assert load_config_for_runners(250, tmp_path).workdir == common.workdir
    assert load_config_for_runners(250, candidate_workdir=root).workdir == root

    def run(config, *_):
        assert config.workdir == root
        assert config.path_manifest_estimation == common.path_manifest_estimation
        stdout, stderr = get_cado_log_directories()
        assert stdout == root / "logs_cado_stdout"
        assert stderr == root / "logs_cado_stderr"

    monkeypatch.delenv("PATH_WORKDIR", raising=False)
    monkeypatch.setattr(las, "run_las_duplicate_removal", run)
    las.runner_las_duplicate_removal(250, candidate_workdir=root)
    assert len(list((root / "logs").glob("05_las_duplicate_removal_*.log"))) == 1
    assert not (root / "250").exists()
    # The original single-candidate hierarchy is unchanged.
    assert common.path_forged_poly == common.workdir / "03_forging/forged.poly"
    assert common.path_folder_las == common.workdir / "04_las"
    assert common.path_report == common.workdir / "07_report/report.md"


def test_completed_legacy_candidate_moves_outputs_without_recomputation(
    tmp_path, monkeypatch
):
    import copy
    import shutil

    common = make_config(tmp_path)
    mock_scores(monkeypatch)
    selected = candidates.rank_candidates(common, "highest")[0]
    root = candidates.candidate_root(common, selected)
    legacy_root = common.workdir / "candidate_runs" / root.name
    legacy = copy.deepcopy(common)
    legacy.set_workdir(legacy_root / "250")
    for attr in (
        "path_manifest_polyselect",
        "path_manifest_estimation",
        "path_estimation_alpha",
        "path_estimation_lognorm",
    ):
        shutil.copyfile(getattr(common, attr), getattr(legacy, attr))
    shutil.copyfile(selected["path"], legacy.path_forged_poly)
    legacy.path_manifest_forging.write_text(
        json.dumps({"lognorm": 10, "alpha": -2, "MurphyE": 4})
    )
    legacy.path_manifest_las.write_text(
        json.dumps({"avg_relations": 5, "total_estimated_unique_relations": 100})
    )
    legacy.path_manifest_filtering.write_text("{}")
    legacy.path_manifest_linalg.write_text(
        json.dumps({"shape": [100, 90], "density": 12})
    )
    legacy.path_matrix_bin.write_bytes(b"matrix-data")
    matrix_inode = legacy.path_matrix_bin.stat().st_ino
    (legacy.workdir / "logs").mkdir()
    (legacy.workdir / "logs/08_filtering_old.log").write_text("old log")
    legacy.serialize(legacy.workdir)
    (legacy_root / "completed.json").write_text("{}")
    old_record = {"id": selected["id"], "root": str(legacy_root)}
    assert (
        candidates.load_candidate_config(common, old_record).workdir == legacy.workdir
    )

    candidates.reuse_legacy_candidate(common, selected, root)
    current = ConfigPipeline.unserialize(root)
    assert (root / "completed.json").exists()
    assert current.path_matrix_bin.read_bytes() == b"matrix-data"
    assert current.path_matrix_bin.stat().st_ino == matrix_inode
    assert current.path_manifest_estimation == common.path_manifest_estimation
    assert (root / "logs/08_filtering_old.log").read_text() == "old log"
    assert not (root / "250").exists()
    assert not (root / "01_polyselect").exists()
    # Legacy saved selections remain readable after moving their outputs.
    assert candidates.load_candidate_config(common, old_record).workdir == root
    assert (
        candidates.load_candidate_results(current, old_record)["las"]["avg_relations"]
        == 5
    )
