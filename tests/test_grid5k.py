import importlib.util
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("grid5k_api", ROOT / "docker/api.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


@pytest.mark.parametrize(
    "workflow,mode,targets",
    [
        ("pipeline", "pipeline", ["pipeline"]),
        ("pipeline", "timings", ["las_2_sided", "las_1_sided"]),
        ("baseline", "pipeline", ["baseline_report"]),
        ("baseline", "timings", ["baseline_las_2_sided", "baseline_las_1_sided"]),
    ],
)
def test_launcher_routes_inside_docker(tmp_path, workflow, mode, targets):
    launcher = tmp_path / "run_grid5k.sh"
    launcher.write_text((ROOT / "docker/run_grid5k.sh").read_text())
    (tmp_path / "rsa-estimator.tar.gz").touch()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in {
        "g5k-setup-docker": "exit 0",
        "gzip": "exit 0",
        "docker": 'if [ "$1" = run ]; then printf "%s\\n" "$@" > "$ARG_LOG"; else cat >/dev/null; fi',
    }.items():
        path = bindir / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)
    log = tmp_path / "args"
    env = dict(
        os.environ,
        PATH=f"{bindir}:{os.environ['PATH']}",
        ARG_LOG=str(log),
        NAME_IMAGE="rsa-estimator",
    )
    subprocess.run(["bash", str(launcher), "250", workflow, mode], env=env, check=True)
    args = log.read_text().splitlines()
    assert args[args.index("make") + 1 :] == targets
    assert "NUM_DIGITS=250" in args


def test_api_dry_run_never_submits(monkeypatch, capsys):
    post = Mock()
    monkeypatch.setattr(api.requests, "post", post)
    monkeypatch.setattr(
        api.getpass, "getpass", Mock(side_effect=AssertionError("password prompt"))
    )
    assert (
        api.main(
            [
                "250",
                "--workflow",
                "baseline",
                "--mode",
                "timings",
                "--cluster",
                "grvingt",
                "--dry-run",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["command"] == "bash ./run_grid5k.sh 250 baseline timings"
    assert payload["properties"] == "(cluster='grvingt')"
    post.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        Mock(
            status_code=403,
            text="Forbidden",
            raise_for_status=Mock(side_effect=requests.HTTPError("403")),
        ),
        Mock(
            status_code=200,
            text="<html>error</html>",
            raise_for_status=Mock(),
            json=Mock(side_effect=ValueError("not JSON")),
        ),
        Mock(
            status_code=200,
            text="{}",
            raise_for_status=Mock(),
            json=Mock(return_value={}),
        ),
    ],
)
def test_api_reports_bad_responses(monkeypatch, capsys, response):
    monkeypatch.setattr(api.getpass, "getpass", lambda _: "secret")
    monkeypatch.setattr(api.requests, "post", Mock(return_value=response))
    assert (
        api.main(
            [
                "250",
                "--workflow",
                "pipeline",
                "--mode",
                "pipeline",
                "--cluster",
                "grdix",
            ]
        )
        == 1
    )
    assert "Unexpected API response" in capsys.readouterr().err
