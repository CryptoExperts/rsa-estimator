import copy
import json
import pickle
from pathlib import Path
from types import SimpleNamespace

import pytest

from baseline.config_baseline import (
    ConfigBaseline,
    load_config_for_runners as load_baseline,
)
from rsa_estimator.compute_las_timings import run_compute_las_timings
from rsa_estimator.pipeline.candidates import (
    load_candidate_config,
    load_candidate_selection,
)
from rsa_estimator.pipeline.config_pipeline import (
    ConfigPipeline,
    load_config_for_runners,
)
from rsa_estimator.pipeline.report import runner_build_report
from rsa_estimator.report_comparison import runner_build_report as comparison_report
from rsa_estimator.workdir_paths import rebase_paths

DOCKER_ROOT = Path("/home/estimator/rsa_estimator/workdir")


def save_docker_config(config, local_root):
    remote = copy.deepcopy(config)
    for key, value in list(vars(remote).items()):
        setattr(remote, key, rebase_paths(value, [(local_root, DOCKER_ROOT)]))
    remote.serialize(config.workdir)
    return (config.workdir / "config.pickle").read_bytes()


def make_experiment(root):
    config = ConfigPipeline({"num_digits": 240, "allow_erasing_previous_data": True})
    config.set_workdir(root / "240")
    config.cado_configs = SimpleNamespace(
        config_las=SimpleNamespace(qmin=100, qmax=1000)
    )
    config.bound_large_sq = 500
    config.path_cado = Path("/home/estimator/cado-nfs/build")
    config.path_cado_polynomial = Path("/home/estimator/reference/c240.poly")
    config.path_hint_table = root / "hints/table"
    config.extra_paths = {"logs": [str(config.workdir / "logs/test.log")]}
    config.path_manifest_las.write_text(
        json.dumps(
            {
                "timings_rusage_small_sq": {"cpu_time": 100},
                "relations_small_sq": {"n_special_q": 10},
            }
        )
    )
    return config


def test_single_config_rebases_only_workdir_paths_without_rewriting_pickle(tmp_path):
    original = make_experiment(tmp_path)
    snapshot = save_docker_config(original, tmp_path)
    loaded = load_config_for_runners(240, tmp_path)
    assert loaded.workdir == original.workdir
    assert loaded.path_manifest_las == original.path_manifest_las
    assert loaded.path_report == original.path_report
    assert loaded.path_hint_table == original.path_hint_table
    assert loaded.path_cado == original.path_cado
    assert loaded.path_cado_polynomial == original.path_cado_polynomial
    assert loaded.extra_paths == original.extra_paths
    assert (original.workdir / "config.pickle").read_bytes() == snapshot
    runner_build_report(240, tmp_path)
    assert original.path_report.is_file()
    assert (original.workdir / "config.pickle").read_bytes() == snapshot


@pytest.mark.parametrize("layout", ["run_candidates", "candidate_runs"])
def test_candidate_and_shared_paths_rebase_for_both_layouts(tmp_path, layout):
    common = make_experiment(tmp_path)
    candidate = copy.deepcopy(common)
    root = common.workdir / layout / "candidate_1_hash"
    if layout == "run_candidates":
        candidate.set_candidate_workdir(root)
    else:
        candidate.set_workdir(root / "240")
    snapshots = {
        common.workdir: save_docker_config(common, tmp_path),
        candidate.workdir: save_docker_config(candidate, tmp_path),
    }
    record = {
        "id": 1,
        "root": str(root),
        "traceback": str(candidate.workdir / "failure_traceback.log"),
    }
    if layout == "run_candidates":
        record["workdir"] = str(candidate.workdir)
    selection = {"ranking": "highest", "candidates": [record]}
    index = common.workdir / "candidate_comparison.json"
    index.write_text(json.dumps(rebase_paths(selection, [(tmp_path, DOCKER_ROOT)])))
    index_snapshot = index.read_bytes()

    local = load_config_for_runners(240, tmp_path)
    local_selection = load_candidate_selection(local)
    assert local_selection == selection
    loaded = load_candidate_config(local, local_selection["candidates"][0])
    assert loaded.workdir == candidate.workdir
    assert loaded.path_report == candidate.path_report
    assert loaded.path_manifest_estimation == candidate.path_manifest_estimation
    # Timing runners load the candidate directly, without its parent config.
    direct = load_config_for_runners(240, tmp_path, candidate_workdir=candidate.workdir)
    assert direct.path_manifest_estimation == candidate.path_manifest_estimation
    if layout == "run_candidates":
        assert loaded.shared_workdir == common.workdir
        assert direct.shared_workdir == common.workdir
    runner_build_report(240, tmp_path)
    assert common.path_report.is_file()
    assert candidate.path_report.is_file()
    assert index.read_bytes() == index_snapshot
    for directory, snapshot in snapshots.items():
        assert (directory / "config.pickle").read_bytes() == snapshot


def test_compute_and_baseline_comparison_work_from_local_mount(tmp_path):
    pipeline = make_experiment(tmp_path)
    baseline = ConfigBaseline({"num_digits": 240, "allow_erasing_previous_data": True})
    baseline.set_workdir(tmp_path / "240_baseline")
    baseline.cado_configs = pipeline.cado_configs
    baseline.bound_large_sq = 500
    baseline.path_manifest_las.write_text(pipeline.path_manifest_las.read_text())
    snapshots = {
        config.workdir: save_docker_config(config, tmp_path)
        for config in (pipeline, baseline)
    }
    loaded_baseline = load_baseline(240, tmp_path)
    assert loaded_baseline.workdir == baseline.workdir
    assert loaded_baseline.path_report == baseline.path_report
    run_compute_las_timings(240, tmp_path, workflow="comparison")
    for config in (pipeline, baseline):
        data = json.loads(config.path_manifest_las.read_text())
        assert data["timing_estimates"]["two_sided"]["cpu_seconds_per_sq"] == 10
        assert config.path_report.is_file()
    comparison_report(240, tmp_path)
    assert (tmp_path / "240_comparison/report.md").is_file()
    for directory, snapshot in snapshots.items():
        assert (directory / "config.pickle").read_bytes() == snapshot


def test_unchanged_config_retains_candidate_fingerprint(tmp_path):
    config = make_experiment(tmp_path)
    config.serialize(config.workdir)
    original = ConfigPipeline.unserialize(config.workdir)
    loaded = load_config_for_runners(240, tmp_path)
    assert pickle.dumps(loaded) == pickle.dumps(original)


def test_prefix_matching_preserves_external_and_neighboring_paths():
    mapping = [(DOCKER_ROOT, Path("/local/workdir"))]
    values = [
        str(DOCKER_ROOT / "240/logs/a.log"),
        str(DOCKER_ROOT) + "_other/240",
        "relative/path",
        "/opt/cado/bin",
    ]
    assert rebase_paths(values, mapping) == [
        "/local/workdir/240/logs/a.log",
        values[1],
        values[2],
        values[3],
    ]
