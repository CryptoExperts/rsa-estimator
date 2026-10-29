import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from rsa_estimator.cado import commands
from rsa_estimator.pipeline import filtering


@pytest.mark.parametrize("returncode", [2, 1, -6])
def test_purge_nonzero_exit_keeps_output_and_raises_purge_error(
    tmp_path, monkeypatch, returncode
):
    error = subprocess.CalledProcessError(
        returncode, "purge", output="out", stderr="err"
    )
    monkeypatch.setattr(commands, "run_cado", Mock(side_effect=error))
    log = tmp_path / "purge.log"
    with pytest.raises(commands.PurgeError):
        commands.purge(log, [])
    assert log.read_text() == "outerr"


@pytest.mark.parametrize("returncode", [0, 2])
def test_unusable_purge_never_proceeds_to_merge(tmp_path, monkeypatch, returncode):
    config = SimpleNamespace(
        path_log_purge=tmp_path / "purge.log",
        path_manifest_filtering=tmp_path / "filtering.manifest",
        path_purged_file=tmp_path / "purged",
        path_fake_relations=tmp_path / "fake",
        n_threads=4,
        cado_configs=SimpleNamespace(
            config_las=SimpleNamespace(qmin=100, qmax=200),
            config_filter=SimpleNamespace(compile_purge_command=lambda *_: []),
        ),
    )

    def purge(*_):
        config.path_log_purge.write_text("no usable result")
        if returncode:
            raise commands.PurgeError(ValueError("exit 2"))

    monkeypatch.setattr(filtering, "purge", purge)
    monkeypatch.setattr(filtering, "build_fake_rels", lambda *_args, **_kwargs: 10)
    merge = Mock()
    replay = Mock()
    monkeypatch.setattr(filtering, "run_merge", merge)
    monkeypatch.setattr(filtering, "run_replay", replay)
    with pytest.raises(commands.PurgeError):
        filtering.run_filtering(config)
    merge.assert_not_called()
    replay.assert_not_called()


@pytest.mark.parametrize("returncode,excess", [(0, -1), (2, -1), (2, 1)])
def test_failed_purge_preserves_diagnostics_and_blocks_filtering(
    tmp_path, monkeypatch, returncode, excess
):
    from rsa_estimator.parsing.parse_purge import NegativeExcess

    config = SimpleNamespace(
        path_log_purge=tmp_path / "purge.log",
        path_manifest_filtering=tmp_path / "filtering.manifest",
        path_purged_file=tmp_path / "purged",
        path_fake_relations=tmp_path / "fake",
        n_threads=4,
        cado_configs=SimpleNamespace(
            config_las=SimpleNamespace(qmin=100, qmax=200),
            config_filter=SimpleNamespace(compile_purge_command=lambda *_: []),
        ),
    )

    def purge(*_):
        config.path_log_purge.write_text(f"nrows=10 ncols=9 excess={excess}")
        if returncode:
            raise commands.PurgeError(ValueError("exit 2"))

    monkeypatch.setattr(filtering, "purge", purge)
    with pytest.raises(commands.PurgeError if returncode else NegativeExcess):
        filtering.run_purge(config)
    import json

    assert json.loads(config.path_manifest_filtering.read_text())["excess"] == excess
