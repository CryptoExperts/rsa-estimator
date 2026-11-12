import sys

from rsa_estimator.cleaning import clean_logs
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline, runner_clean_logs


def test_clean_logs_removes_nested_logs_and_preserves_results_and_external_paths(
    tmp_path,
):
    workdir = tmp_path / "240"
    for relative in (
        "logs/python.log",
        "logs_cado_stdout/las.log",
        "logs_cado_stderr/las.log",
        "run_candidates/candidate_1/logs/python.log",
        "candidate_runs/candidate_2/240/logs_cado_stderr/las.log",
        "run_candidates/candidate_1/04_las/one_sided/run_1/logs/las.out",
    ):
        path = workdir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("log")
    preserved = [
        workdir / "01_polyselect/polyselect.log",
        workdir / "run_candidates/candidate_1/04_las/las.manifest",
        tmp_path / "250/logs/python.log",
        tmp_path / "240_baseline/logs/python.log",
        tmp_path / "external/logs/keep.log",
    ]
    for path in preserved:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("keep")
    (workdir / "external").symlink_to(tmp_path / "external", target_is_directory=True)
    (workdir / "run_candidates/candidate_1/logs_cado_stdout").symlink_to(
        tmp_path / "external/logs", target_is_directory=True
    )
    assert clean_logs(workdir) == 7
    assert not (workdir / "logs").exists()
    assert not (workdir / "run_candidates/candidate_1/logs_cado_stdout").is_symlink()
    for path in preserved:
        assert path.read_text() == "keep"
    assert clean_logs(workdir) == 0


def test_clean_all_includes_candidate_and_cado_logs(tmp_path):
    config = ConfigPipeline({"num_digits": 240})
    config.set_workdir(tmp_path / "240")
    config.serialize(config.workdir)
    for relative in (
        "logs",
        "logs_cado_stdout",
        "logs_cado_stderr",
        "run_candidates/winner/logs",
    ):
        directory = config.workdir / relative
        directory.mkdir(parents=True)
        (directory / "test.log").write_text("log")
    config.clean_all()
    assert not (config.workdir / "config.pickle").exists()
    assert not any(config.workdir.rglob("test.log"))


def test_clean_logs_command_works_without_saved_config(tmp_path, monkeypatch):
    directory = tmp_path / "240/logs"
    directory.mkdir(parents=True)
    (directory / "test.log").write_text("log")
    monkeypatch.setenv("PATH_WORKDIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["clean-logs", "240"])
    runner_clean_logs()
    assert not directory.exists()
    runner_clean_logs()
    assert clean_logs(tmp_path / "absent") == 0
