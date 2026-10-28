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
@pytest.mark.parametrize("extra", [[], ["5", "highest"]])
def test_launcher_routes_inside_docker(tmp_path, workflow, mode, targets, extra):
    if extra and (workflow, mode) != ("pipeline", "pipeline"):
        pytest.skip("Multi-candidate runs only apply to the full pipeline")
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
    subprocess.run(
        ["bash", str(launcher), "250", workflow, mode, *extra], env=env, check=True
    )
    args = log.read_text().splitlines()
    assert args[args.index("make") + 1 :] == targets + [
        f"N_CANDIDATES={extra[0] if extra else '1'}",
        f"CANDIDATE_RANKING={extra[1] if extra else 'reference'}",
    ]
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


def test_candidate_api_payload():
    args = api.parse_args(
        [
            "250",
            "--workflow",
            "pipeline",
            "--mode",
            "pipeline",
            "--cluster",
            "grdix",
            "--n-candidates",
            "5",
            "--candidate-ranking",
            "highest",
        ]
    )
    payload = api.build_payload(args)
    assert payload["command"] == "bash ./run_grid5k.sh 250 pipeline pipeline 5 highest"
    assert "top5_highest" in payload["name"]


@pytest.mark.parametrize(
    "workflow,mode,count,ranking",
    [
        ("baseline", "pipeline", "5", "reference"),
        ("pipeline", "timings", "5", "reference"),
        ("pipeline", "pipeline", "0", "reference"),
        ("pipeline", "pipeline", "1", "highest"),
        ("pipeline", "pipeline", "5", "invalid"),
    ],
)
def test_invalid_candidate_options(workflow, mode, count, ranking):
    with pytest.raises(SystemExit):
        api.parse_args(
            [
                "250",
                "--workflow",
                workflow,
                "--mode",
                mode,
                "--cluster",
                "grdix",
                "--n-candidates",
                count,
                "--candidate-ranking",
                ranking,
            ]
        )
    result = subprocess.run(
        [
            "bash",
            str(ROOT / "docker/run_grid5k.sh"),
            "250",
            workflow,
            mode,
            count,
            ranking,
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "archive" not in result.stderr  # Validation happens before Docker setup.
