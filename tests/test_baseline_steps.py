import json
from pathlib import Path
import struct
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from baseline import steps
from rsa_estimator.pipeline import las
from test_las_steps import make_config


@pytest.mark.parametrize("step", ["duplicate_removal", "two_sided", "one_sided"])
def test_baseline_uses_reference_polynomial(tmp_path, monkeypatch, step):
    config = make_config(tmp_path, 150)
    config.path_cado_polynomial = tmp_path / "reference.poly"
    config.path_relations = config.path_folder_las / "cado_relations.las"
    config.path_manifest_las = config.path_folder_las / "las.manifest"
    config.memory_margin = 80
    config.path_hint_table = tmp_path / "hints"
    config.path_hint_table.touch()
    monkeypatch.setattr(steps, "load_config_for_runners", lambda *_: config)
    run = Mock(return_value={"cpu_time": 1})
    one_sided = Mock()
    monkeypatch.setattr(las, "run_las_on_block", run)
    monkeypatch.setattr(las, "run_one_sided_las_on_block", one_sided)
    monkeypatch.setattr(
        las, "parse_and_export_results_las", lambda _: {"avg_relations": 2}
    )

    getattr(steps, f"runner_las_{step}").__wrapped__(250, tmp_path)

    assert (config.path_folder_las / f"las_{step}.stamp").exists()
    if step == "one_sided":
        one_sided.assert_called_once_with(
            config, 150, 200, path_polynomial=config.path_cado_polynomial
        )
        run.assert_not_called()
    else:
        for call in run.call_args_list:
            assert call.args[1] == config.path_cado_polynomial
            assert call.kwargs["memory_margin"] == 80
            assert call.kwargs["path_hint_table"] == config.path_hint_table
            assert call.kwargs["with_dup_removal"] == (step == "duplicate_removal")
        manifest = json.loads(config.path_manifest_las.read_text())
        if step == "duplicate_removal":
            assert "total_estimated_unique_relations" in manifest
            assert (
                str(config.path_folder_las / "cado_relations_unique.las_100_200")
                in manifest["created_files"]
            )
        else:
            assert manifest["timings_rusage_small_sq"] == {"cpu_time": 1}
            assert "relations_small_sq" in manifest


def test_baseline_linalg_exports_success_only(tmp_path, monkeypatch):
    filtering_manifest = tmp_path / "filtering.manifest"
    filtering_manifest.write_text("{}")
    config = SimpleNamespace(
        path_random_matrix=tmp_path / "matrix.bin",
        path_log_bwc=tmp_path / "bwc.log",
        path_workdir_linalg=tmp_path / "wdir",
        path_manifest_linalg=tmp_path / "linalg.manifest",
        path_manifest_filtering=filtering_manifest,
        path_matrix_bin_rw=tmp_path / "filtered.rw.bin",
        path_matrix_bin_cw=tmp_path / "filtered.cw.bin",
        shrink_factor=10,
        grid_thread="2x2",
        cado_configs=SimpleNamespace(
            config_linalg=SimpleNamespace(
                compile_bwc_pl_command=Mock(return_value=["args"])
            )
        ),
    )
    monkeypatch.setattr(steps, "load_config_for_runners", lambda *_: config)
    config.path_matrix_bin_rw.write_bytes(struct.pack("<10I", *([12] * 10)))
    config.path_matrix_bin_cw.write_bytes(struct.pack("<9I", *([0] * 9)))
    generate = Mock()
    monkeypatch.setattr(steps, "generate_random_matrix", generate)
    bwc = Mock(side_effect=RuntimeError("failed"))
    monkeypatch.setattr(steps, "bwc_pl", bwc)
    with pytest.raises(RuntimeError):
        steps.runner_linalg_baseline.__wrapped__(250, tmp_path)
    assert not config.path_manifest_linalg.exists()
    bwc.side_effect = None
    bwc.return_value = {"cpu_time": 42}
    steps.runner_linalg_baseline.__wrapped__(250, tmp_path)
    generate.assert_called_with(config, (100, 90), 12)
    result = json.loads(config.path_manifest_linalg.read_text())
    assert result["shape"] == [100, 90]
    assert result["density"] == 12
    assert result["timings_rusage"] == {"cpu_time": 42}
    assert Path(result["source_manifest"]) == filtering_manifest


def test_bwc_returns_serializable_timings(tmp_path, monkeypatch):
    from rsa_estimator.cado import commands

    monkeypatch.setattr(commands, "get_cado_build_dir", lambda: tmp_path)
    monkeypatch.setattr(commands.os, "putenv", lambda *_: None)
    monkeypatch.setattr(
        commands, "run_cado", Mock(return_value=(object(), {"cpu_time": 42}))
    )
    result = commands.bwc_pl([], stdout=tmp_path / "bwc.log")
    assert json.loads(json.dumps(result)) == {"cpu_time": 42}


@pytest.mark.parametrize("baseline", [False, True])
def test_filtering_uses_unique_sample_and_correct_polynomial(
    tmp_path, monkeypatch, baseline
):
    from baseline.config_baseline import ConfigBaseline
    from rsa_estimator.pipeline import filtering

    config = ConfigBaseline({"allow_erasing_previous_data": False})
    config.set_workdir(tmp_path / "work")
    config.path_cado_polynomial = tmp_path / "reference.poly"
    config.path_forged_poly = tmp_path / "forged.poly"
    config.path_forged_relations_unique = config.path_folder_las / "forged_unique.las"
    config.n_threads = 4
    config.shrink_factor = 10
    compile_fake = Mock(return_value=["fake args"])
    config.cado_configs = SimpleNamespace(
        config_las=SimpleNamespace(qmin=100, qmax=200),
        compile_command_fake_rels=compile_fake,
    )
    monkeypatch.setattr(steps, "load_config_for_runners", lambda *_: config)
    monkeypatch.setattr(filtering, "load_config_for_runners", lambda *_: config)
    monkeypatch.setattr(
        filtering,
        "fake_rels",
        lambda path, **_: path.write_text("# header\nrelation\n"),
    )
    calls = []
    for name in ["run_purge", "run_merge", "run_replay"]:
        monkeypatch.setattr(
            filtering, name, lambda config, name=name: calls.append(name)
        )
    runner = steps.runner_filtering if baseline else filtering.runner_filtering
    runner.__wrapped__(250, tmp_path)
    compile_fake.assert_called_once_with(
        config.path_cado_polynomial if baseline else config.path_forged_poly,
        config.path_folder_las / "cado_relations_unique.las"
        if baseline
        else config.path_forged_relations_unique,
        4,
        10,
        100,
        200,
    )
    assert calls == ["run_purge", "run_merge", "run_replay"]
    assert json.loads(config.path_manifest_filtering.read_text())["nrels"] == 1
    if baseline:
        stamp = config.path_folder_filtering / "filtering.stamp"
        assert stamp.exists()
        stamp.unlink()
        monkeypatch.setattr(
            filtering, "run_merge", Mock(side_effect=RuntimeError("merge failed"))
        )
        with pytest.raises(RuntimeError):
            runner.__wrapped__(250, tmp_path)
        assert not stamp.exists()
