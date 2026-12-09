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
        ("estimation", "sizes", ["pipeline"]),
        ("estimation", "timings", ["timings"]),
        ("baseline", "sizes", ["baseline_sizes"]),
        ("baseline", "timings", ["baseline_timings"]),
        ("comparison", "sizes", ["comparison"]),
        ("comparison", "timings", ["comparison_timings"]),
    ],
)
@pytest.mark.parametrize("extra", [[], ["5", "highest"]])
@pytest.mark.parametrize("digits", [250, 308])
def test_launcher_routes_inside_docker(
    tmp_path, workflow, mode, targets, extra, digits
):
    if digits == 308 and (workflow, mode) != ("estimation", "sizes"):
        pytest.skip("Prospective supports only estimation/sizes")
    if extra and (workflow, mode) not in (
        ("estimation", "sizes"),
        ("comparison", "sizes"),
    ):
        pytest.skip(
            "Multi-candidate runs require estimation or comparison in sizes mode"
        )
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
        ["bash", str(launcher), str(digits), workflow, mode, *extra],
        env=env,
        check=True,
    )
    args = log.read_text().splitlines()
    assert args[args.index("make") + 1 :] == (
        ["prospective"] if digits == 308 else targets
    ) + [
        f"N_CANDIDATES={extra[0] if extra else '1'}",
        f"CANDIDATE_RANKING={extra[1] if extra else ('highest' if digits == 308 else 'reference')}",
    ]
    assert f"NUM_DIGITS={digits}" in args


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
                "estimation",
                "--mode",
                "sizes",
                "--cluster",
                "grdix",
            ]
        )
        == 1
    )
    assert "Unexpected API response" in capsys.readouterr().err


@pytest.mark.parametrize("workflow", ["estimation", "comparison"])
def test_candidate_api_payload(workflow):
    args = api.parse_args(
        [
            "250",
            "--workflow",
            workflow,
            "--mode",
            "sizes",
            "--cluster",
            "grdix",
            "--n-candidates",
            "5",
            "--candidate-ranking",
            "highest",
        ]
    )
    payload = api.build_payload(args)
    assert payload["command"] == f"bash ./run_grid5k.sh 250 {workflow} sizes 5 highest"
    assert "top5_highest" in payload["name"]


def test_comparison_timings_api_uses_saved_selection():
    args = api.parse_args(
        [
            "250",
            "--workflow",
            "comparison",
            "--mode",
            "timings",
            "--cluster",
            "grdix",
        ]
    )
    assert (
        api.build_payload(args)["command"]
        == "bash ./run_grid5k.sh 250 comparison timings"
    )


@pytest.mark.parametrize(
    "workflow,mode,count,ranking",
    [
        ("baseline", "sizes", "5", "reference"),
        ("estimation", "timings", "5", "reference"),
        ("estimation", "sizes", "0", "reference"),
        ("estimation", "sizes", "1", "highest"),
        ("estimation", "sizes", "5", "invalid"),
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


def test_prospective_api_defaults_to_highest():
    args = api.parse_args(
        [
            "308",
            "--workflow",
            "estimation",
            "--mode",
            "sizes",
            "--cluster",
            "grdix",
            "--n-candidates",
            "5",
        ]
    )
    assert args.candidate_ranking == "highest"
    assert (
        api.build_payload(args)["command"]
        == "bash ./run_grid5k.sh 308 estimation sizes 5 highest"
    )


def test_prospective_sample_override_creates_fresh_runs(tmp_path):
    args = api.parse_args(
        [
            "308",
            "--workflow",
            "estimation",
            "--mode",
            "sizes",
            "--cluster",
            "grdix",
            "--n-special-q",
            "64",
        ]
    )
    payload = api.build_payload(args)
    assert payload["command"] == (
        "env PROSPECTIVE_SPECIAL_Q=64 bash ./run_grid5k_isolated.sh 308 estimation sizes"
    )
    assert payload["name"].endswith("_sq64")

    launcher = tmp_path / "run_grid5k_isolated.sh"
    launcher.write_text((ROOT / "docker/run_grid5k.sh").read_text())
    (tmp_path / "rsa-estimator.tar.gz").touch()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("g5k-setup-docker", "gzip", "make"):
        command = bindir / name
        command.write_text("#!/bin/sh\nexit 0\n")
        command.chmod(0o755)
    docker = bindir / "docker"
    docker.write_text(
        "#!/usr/bin/env python3\n"
        "import subprocess, sys\n"
        "args = sys.argv\n"
        "if args[1] == 'run':\n"
        "    mount = args[args.index('-v') + 1]\n"
        "    command = args[args.index('bash'):]\n"
        "    command[4] = mount.split(':', 1)[0]\n"
        "    sys.exit(subprocess.run(command).returncode)\n"
    )
    docker.chmod(0o755)
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    original_config = (
        ROOT / "src/benches/prospective/RSA_1024/configs/308.json5"
    ).read_text()

    env = dict(
        os.environ,
        PATH=f"{bindir}:{os.environ['PATH']}",
        WORKDIR_GRID5K=str(workdir),
        NAME_IMAGE="rsa-estimator",
        PROSPECTIVE_SPECIAL_Q="64",
        OAR_JOB_ID="123",
    )
    for _ in range(2):
        subprocess.run(
            ["bash", str(launcher), "308", "estimation", "sizes"],
            env=env,
            cwd=ROOT,
            check=True,
        )

    runs = list(workdir.glob("prospective-sq64-123-*"))
    assert len(runs) == 2
    for run in runs:
        assert (run / "configs/308.json5").read_text() == original_config.replace(
            '"n_special_q": 1024', '"n_special_q": 64'
        )


@pytest.mark.parametrize("workflow,size_target,timing_target", [
    ("estimation", "pipeline", "timings"),
    ("baseline", "baseline_sizes", "baseline_timings"),
    ("comparison", "comparison", "comparison_timings"),
])
@pytest.mark.parametrize("fail_sizes", [False, True])
def test_all_runs_sizes_before_timings(tmp_path, workflow, size_target, timing_target, fail_sizes):
    args = api.parse_args(["250", "--workflow", workflow, "--mode", "all",
                           "--cluster", "grvingt"])
    assert api.build_payload(args)["command"] == f"bash ./run_grid5k.sh 250 {workflow} all"
    launcher = tmp_path / "run_grid5k.sh"
    launcher.write_text((ROOT / "docker/run_grid5k.sh").read_text())
    (tmp_path / "rsa-estimator.tar.gz").touch()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    commands = {
        "g5k-setup-docker": "exit 0",
        "gzip": "exit 0",
        "docker": 'if [ "$1" = run ]; then while [ "$1" != bash ]; do shift; done; exec "$@"; else cat >/dev/null; fi',
        "make": 'echo "$1" >> "$ARG_LOG"; if [ "$1" = "$FAIL_TARGET" ]; then exit 1; fi',
    }
    for name, body in commands.items():
        command = bindir / name
        command.write_text("#!/bin/sh\n" + body + "\n")
        command.chmod(0o755)
    log = tmp_path / "calls"
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}",
               ARG_LOG=str(log), NAME_IMAGE="rsa-estimator",
               FAIL_TARGET=size_target if fail_sizes else "", MAKEFLAGS="-j8")
    result = subprocess.run(["bash", str(launcher), "250", workflow, "all"], env=env)
    assert (result.returncode != 0) == fail_sizes
    assert log.read_text().splitlines() == ([size_target] if fail_sizes else [size_target, timing_target])
