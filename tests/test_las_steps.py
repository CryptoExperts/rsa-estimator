from pathlib import Path
from types import SimpleNamespace

from rsa_estimator.pipeline import las


def make_config(tmp_path, bound_large_sq):
    las_dir = tmp_path / "04_las"
    las_dir.mkdir()
    factor_base = las_dir / "factor_base.fb1.gz"
    factor_base.touch()
    return SimpleNamespace(
        cado_configs=SimpleNamespace(
            config_las=SimpleNamespace(qmin=100, qmax=200, compile_command_makefb=None)
        ),
        bound_large_sq=bound_large_sq,
        path_folder_las=las_dir,
        path_factor_base=factor_base,
        path_forged_poly=tmp_path / "forged.poly",
        path_forged_relations_unique=las_dir / "unique.las",
        path_forged_relations=las_dir / "relations.las",
        n_threads=4,
        n_special_q=8,
    )


def test_duplicate_removal_is_independent(tmp_path, monkeypatch):
    config = make_config(tmp_path, bound_large_sq=150)
    monkeypatch.setattr(las, "load_config_for_runners", lambda *_: config)
    calls = []
    monkeypatch.setattr(
        las,
        "run_las_on_block",
        lambda *args, **kwargs: calls.append(kwargs) or {"cpu_time": 1},
    )
    monkeypatch.setattr(las, "parse_and_export_results_las", lambda _: {})
    monkeypatch.setattr(las, "update_manifest", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        las,
        "run_one_sided_las_on_block",
        lambda *_: (_ for _ in ()).throw(AssertionError("must not be called")),
    )

    las.runner_las_duplicate_removal.__wrapped__(155, tmp_path)

    assert [(call["q0"], call["q1"], call["n_samples"]) for call in calls] == [
        (100, 200, 8),
    ]
    assert (config.path_folder_las / "las_duplicate_removal.stamp").exists()
    assert not (config.path_folder_las / "las_two_sided.stamp").exists()
    assert not (config.path_folder_las / "las_one_sided.stamp").exists()


def test_two_sided_does_not_run_duplicate_removal_or_one_sided(tmp_path, monkeypatch):
    config = make_config(tmp_path, bound_large_sq=150)
    monkeypatch.setattr(las, "load_config_for_runners", lambda *_: config)
    calls = []
    monkeypatch.setattr(
        las,
        "run_las_on_block",
        lambda *args, **kwargs: calls.append(kwargs) or {"cpu_time": 1},
    )
    monkeypatch.setattr(las, "parse_and_export_results_las", lambda _: {})
    monkeypatch.setattr(las, "update_manifest", lambda *args, **kwargs: None)

    las.runner_las_two_sided.__wrapped__(155, tmp_path)

    assert [(call["q0"], call["q1"], call["n_samples"]) for call in calls] == [
        (100, 150, 0),
        (100, 150, 8),
        (150, 200, 0),
    ]
    assert (config.path_folder_las / "las_two_sided.stamp").exists()
    assert not (config.path_folder_las / "las_duplicate_removal.stamp").exists()


def test_one_sided_runs_independently(tmp_path, monkeypatch):
    config = make_config(tmp_path, bound_large_sq=150)
    monkeypatch.setattr(las, "load_config_for_runners", lambda *_: config)
    calls = []
    monkeypatch.setattr(
        las, "run_one_sided_las_on_block", lambda *args: calls.append(args)
    )

    las.runner_las_one_sided.__wrapped__(155, tmp_path)

    assert calls == [(config, 150, 200)]
    assert (config.path_folder_las / "las_one_sided.stamp").exists()
    assert not (config.path_folder_las / "las_two_sided.stamp").exists()


def test_one_sided_skips_without_large_q_interval(tmp_path, monkeypatch):
    config = make_config(tmp_path, bound_large_sq=0)
    monkeypatch.setattr(las, "load_config_for_runners", lambda *_: config)
    monkeypatch.setattr(
        las,
        "run_one_sided_las_on_block",
        lambda *_: (_ for _ in ()).throw(AssertionError("must not be called")),
    )

    las.runner_las_one_sided.__wrapped__(155, tmp_path)

    assert (config.path_folder_las / "las_one_sided.stamp").exists()


def test_legacy_runner_delegates_to_two_sided(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        las, "runner_las_two_sided", lambda *args: calls.append(args) or "done"
    )

    assert las.runner_las_forged_poly(155, Path(tmp_path)) == "done"
    assert calls == [(155, Path(tmp_path))]
