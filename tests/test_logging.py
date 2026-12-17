import logging
import os
import pickle
import subprocess
from logging.handlers import SocketHandler

import pytest

from baseline.config_baseline import (
    ConfigBaseline,
)
from baseline.config_baseline import (
    load_config_for_runners as load_baseline,
)
from rsa_estimator.cado.runner import run_cado
from rsa_estimator.logging import configure_logging, logged_step
from rsa_estimator.pipeline.config_pipeline import (
    ConfigPipeline,
    load_config_for_runners,
)


@pytest.fixture(autouse=True)
def logging_state(monkeypatch):
    monkeypatch.setattr(SocketHandler, "emit", lambda self, record: None)
    states = []
    for name in ("rsa_estimator", "baseline"):
        logger = logging.getLogger(name)
        states.append((logger, logger.handlers[:], logger.level, logger.propagate))
        logger.handlers = []
    yield
    handlers = set()
    for logger, previous, level, propagate in states:
        handlers.update(logger.handlers)
        logger.handlers = previous
        logger.setLevel(level)
        logger.propagate = propagate
    for handler in handlers:
        handler.close()


def test_routing_reruns_and_restoration(tmp_path, capsys):
    parent = logging.getLogger("rsa_estimator")
    original = logging.NullHandler()
    parent.addHandler(original)
    parent.setLevel(logging.WARNING)
    parent.propagate = True
    previous_handlers = parent.handlers[:]
    active_handlers = []

    @logged_step("01_example")
    def runner(num_digits=None, path_workdir_root=None):
        active_handlers.extend(parent.handlers)
        parent.debug("Detailed coefficients")
        parent.info("Progress summary")
        logging.getLogger("baseline.steps").info("Baseline message")
        return 42

    assert runner(155, tmp_path) == 42
    assert runner(num_digits=155, path_workdir_root=tmp_path) == 42
    logs = list((tmp_path / "155" / "logs").glob("01_example_*.log"))
    assert len(logs) == 2
    for log in logs:
        content = log.read_text()
        assert "Detailed coefficients" in content
        assert "Baseline message" in content
        assert "Starting 01_example" in content
        assert "Completed 01_example" in content
        assert "\033[" not in content
    console = capsys.readouterr().err
    assert "Progress summary" in console
    assert "Detailed coefficients" not in console
    assert "\033[" not in console
    assert parent.handlers == previous_handlers
    assert parent.level == logging.WARNING
    assert parent.propagate is True
    assert all(
        h.stream is None for h in active_handlers if isinstance(h, logging.FileHandler)
    )


@pytest.mark.parametrize(
    "failure", [ValueError("broken"), SystemExit(3), KeyboardInterrupt()]
)
def test_failure_preserved(tmp_path, failure):
    @logged_step("02_failure", baseline=True)
    def runner(num_digits, path_workdir):
        raise failure

    with pytest.raises(type(failure)) as raised:
        runner(155, tmp_path)
    assert raised.value is failure
    content = next((tmp_path / "155_baseline/logs").glob("*.log")).read_text()
    assert "Failed 02_failure" in content
    assert "Traceback" in content
    assert "Completed" not in content


def test_successful_exit(tmp_path):
    @logged_step("00_exit")
    def runner(num_digits, path_workdir):
        raise SystemExit(0)

    with pytest.raises(SystemExit) as raised:
        runner(155, tmp_path)
    assert raised.value.code == 0
    assert "Completed" in next((tmp_path / "155/logs").glob("*.log")).read_text()


def test_cli_environment_overrides(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PATH_WORKDIR", str(tmp_path))
    monkeypatch.setenv("RSA_ESTIMATOR_CONSOLE_LEVEL", "DEBUG")
    monkeypatch.setenv("RSA_ESTIMATOR_FILE_LEVEL", "WARNING")
    monkeypatch.setattr("sys.argv", ["runner", "155"])

    @logged_step("03_cli")
    def runner():
        logging.getLogger("rsa_estimator").debug("CLI details")
        logging.getLogger("rsa_estimator").warning("CLI warning")

    runner()
    assert "CLI details" in capsys.readouterr().err
    content = next((tmp_path / "155/logs").glob("*.log")).read_text()
    assert "CLI details" not in content
    assert "CLI warning" in content


@pytest.mark.parametrize(
    "tty,no_color,colored",
    [(True, False, True), (False, False, False), (True, True, False)],
)
def test_color_and_plain_file_socket(tmp_path, monkeypatch, tty, no_color, colored):
    import io

    stream = io.StringIO()
    stream.isatty = lambda: tty
    monkeypatch.setattr("sys.stderr", stream)
    monkeypatch.delenv("NO_COLOR", raising=False)
    if no_color:
        monkeypatch.setenv("NO_COLOR", "")
    socket_records = []
    monkeypatch.setattr(
        SocketHandler,
        "emit",
        lambda self, record: socket_records.append(record.levelname),
    )
    logger = configure_logging(file=tmp_path / "output.log", socket=True)
    logger.warning("A warning")
    assert ("\033[" in stream.getvalue()) is colored
    assert "\033[" not in (tmp_path / "output.log").read_text()
    assert socket_records == ["INFO", "WARNING"]


@pytest.mark.parametrize("config_class", [ConfigPipeline, ConfigBaseline])
def test_setup_logs_do_not_count_as_data(tmp_path, config_class):
    workdir = tmp_path / "155"
    (workdir / "logs").mkdir(parents=True)
    (workdir / "logs/setup.log").write_text("start")
    config = config_class({"allow_erasing_previous_data": False})
    config.set_workdir(workdir)
    assert (workdir / "logs/setup.log").read_text() == "start"
    with pytest.raises(FileExistsError):
        config_class({"allow_erasing_previous_data": False}).set_workdir(workdir)


def test_config_cross_loading_keeps_baseline_log(tmp_path):
    for suffix, cls in [("", ConfigPipeline), ("_baseline", ConfigBaseline)]:
        workdir = tmp_path / f"155{suffix}"
        workdir.mkdir()
        with (workdir / "config.pickle").open("wb") as file:
            pickle.dump(cls({}), file)

    @logged_step("04_baseline_linalg", baseline=True)
    def runner(num_digits, path_workdir_root):
        load_baseline(num_digits, path_workdir_root)
        before = logging.getLogger("rsa_estimator").handlers[:]
        load_config_for_runners(num_digits, path_workdir_root)
        assert logging.getLogger("rsa_estimator").handlers == before
        logging.getLogger("baseline").info("Loaded both configs")

    runner(155, tmp_path)
    assert (
        "Loaded both configs"
        in next((tmp_path / "155_baseline/logs").glob("*.log")).read_text()
    )
    assert not (tmp_path / "155/logs").exists()


def test_missing_config_is_logged(tmp_path):
    @logged_step("01_missing")
    def runner(num_digits, path_workdir_root):
        load_config_for_runners(num_digits, path_workdir_root)

    with pytest.raises(ValueError, match="Config not found"):
        runner(155, tmp_path)
    assert "Config not found" in next((tmp_path / "155/logs").glob("*.log")).read_text()


@pytest.mark.parametrize("returncode,check", [(0, True), (2, False), (2, True)])
def test_cado_diagnostics_and_raw_files(tmp_path, monkeypatch, returncode, check):
    stdout = tmp_path / "raw.out"
    stderr = tmp_path / "raw.err"
    monkeypatch.setattr(
        "rsa_estimator.cado.runner.get_cado_build_dir", lambda: tmp_path
    )

    def mock_run(command, **kwargs):
        kwargs["stdout"].write(b"raw stdout\n")
        kwargs["stderr"].write(b"raw stderr\n")
        if kwargs["check"] and returncode:
            raise subprocess.CalledProcessError(returncode, command)
        return subprocess.CompletedProcess(command, returncode)

    monkeypatch.setattr(subprocess, "run", mock_run)

    @logged_step("01_cado")
    def runner(num_digits, path_workdir_root):
        return run_cado(
            "polyselect", "argument", stdout=stdout, stderr=stderr, check=check
        )

    if returncode and check:
        with pytest.raises(subprocess.CalledProcessError):
            runner(155, tmp_path)
    else:
        result, times = runner(155, tmp_path)
        assert result.returncode == returncode
        assert times["wct_time"] >= 0
    assert stdout.read_text() == "raw stdout\n"
    assert stderr.read_text() == "raw stderr\n"
    cado_stdout = list((tmp_path / "155/logs_cado_stdout").glob("*.log"))
    cado_stderr = list((tmp_path / "155/logs_cado_stderr").glob("*.log"))
    assert len(cado_stdout) == len(cado_stderr) == 1
    assert cado_stdout[0].read_text() == "raw stdout\n"
    assert cado_stderr[0].read_text() == "raw stderr\n"
    content = next((tmp_path / "155/logs").glob("*.log")).read_text()
    assert str(stdout) in content and str(stderr) in content
    assert f"return code {returncode}" in content
    assert "seconds" in content
    assert "raw stdout\n" not in content


def test_cado_default_and_captured_output_are_centrally_logged(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "rsa_estimator.cado.runner.get_cado_build_dir", lambda: tmp_path
    )

    def mock_run(command, **kwargs):
        if kwargs.get("capture_output"):
            return subprocess.CompletedProcess(
                command, 0, "captured out", "captured err"
            )
        kwargs["stdout"].write(b"default out")
        kwargs["stderr"].write(b"default err")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", mock_run)

    @logged_step("01_cado")
    def runner(num_digits, path_workdir_root):
        run_cado("default")
        return run_cado("captured", capture_output=True)

    result, _ = runner(155, tmp_path)
    assert result.stdout == "captured out"
    assert result.stderr == "captured err"
    stdout_logs = {
        path.name.split("_")[0]: path.read_text()
        for path in (tmp_path / "155/logs_cado_stdout").glob("*.log")
    }
    stderr_logs = {
        path.name.split("_")[0]: path.read_text()
        for path in (tmp_path / "155/logs_cado_stderr").glob("*.log")
    }
    assert stdout_logs == {"default": "default out", "captured": "captured out"}
    assert stderr_logs == {"default": "default err", "captured": "captured err"}


def test_cado_can_skip_central_output_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "rsa_estimator.cado.runner.get_cado_build_dir", lambda: tmp_path
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0, "output", "diagnostics"
        ),
    )

    @logged_step("01_cado")
    def runner(num_digits, path_workdir_root):
        return run_cado("score", capture_output=True, log_output=False)

    result, _ = runner(155, tmp_path)
    assert result.stdout == "output"
    assert result.stderr == "diagnostics"
    assert not (tmp_path / "155/logs_cado_stdout").exists()
    assert not (tmp_path / "155/logs_cado_stderr").exists()


def test_cado_can_log_only_stderr(tmp_path, monkeypatch):
    output = tmp_path / "relations"
    monkeypatch.setattr(
        "rsa_estimator.cado.runner.get_cado_build_dir", lambda: tmp_path
    )

    def mock_run(command, **kwargs):
        kwargs["stdout"].write("relations")
        kwargs["stderr"].write(b"diagnostics")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", mock_run)

    @logged_step("01_cado")
    def runner(num_digits, path_workdir_root):
        run_cado(
            "fake_rels",
            stdout=output,
            log_output=False,
            log_stderr=True,
        )

    runner(155, tmp_path)
    assert output.read_text() == "relations"
    assert not list((tmp_path / "155/logs_cado_stdout").glob("*.log"))
    stderr_logs = list((tmp_path / "155/logs_cado_stderr").glob("*.log"))
    assert len(stderr_logs) == 1
    assert stderr_logs[0].read_text() == "diagnostics"


def test_score_disables_central_output_logs(monkeypatch):
    from rsa_estimator.cado import commands

    calls = []

    def mock_run_cado(*args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, "score output"), {}

    monkeypatch.setattr(commands, "run_cado", mock_run_cado)
    assert commands.score("input.poly") == "score output"
    assert calls[0][1]["log_output"] is False


def test_fake_rels_logs_only_stderr(monkeypatch):
    from rsa_estimator.cado import commands

    calls = []
    monkeypatch.setattr(
        commands,
        "run_cado",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    commands.fake_rels("relations", ["-poly", "input.poly"])
    assert calls[0][1]["log_output"] is False
    assert calls[0][1]["log_stderr"] is True


@pytest.mark.parametrize("baseline", [False, True])
@pytest.mark.parametrize("layout", ["override", "installer", "out_of_tree"])
def test_actual_setup_creates_log_and_protects_data(
    tmp_path, monkeypatch, baseline, layout
):
    from baseline.setup import setup_baseline
    from rsa_estimator.pipeline.pipeline import setup_pipeline

    root = tmp_path / "workdir"
    source = tmp_path / "cado"
    cado = (
        tmp_path / "separate-build"
        if layout == "out_of_tree"
        else source / "build" / "test-host"
    )
    cado.mkdir(parents=True)
    parameters = source / "parameters" / "factor"
    monkeypatch.delenv("PATH_CADO_PARAMETERS", raising=False)
    if layout == "override":
        parameters = tmp_path / "parameters"
        monkeypatch.setenv("PATH_CADO_PARAMETERS", str(parameters))
    elif layout == "out_of_tree":
        (cado / "CMakeCache.txt").write_text(
            f"CMAKE_HOME_DIRECTORY:INTERNAL={source}\n"
        )
    parameters.mkdir(parents=True)
    (parameters / "params.c155").write_text("")
    polynomials = tmp_path / "polynomials"
    polynomials.mkdir()
    (polynomials / "c155.poly").write_text("")
    config = tmp_path / "155.json5"
    config.write_text('{"allow_erasing_previous_data": false}')
    sysconf = os.sysconf

    def sysconf_for_test_node(name):
        if name == "SC_PAGE_SIZE":
            return 4096
        if name == "SC_PHYS_PAGES":
            return 192 * (1 << 30) // 4096
        return sysconf(name)

    monkeypatch.setattr(os, "sysconf", sysconf_for_test_node)
    # Selecting the wrong digit count must not accidentally load another config.
    (tmp_path / "250.json5").write_text("invalid json")
    monkeypatch.setenv("CADO_BUILD_DIR", str(cado))
    monkeypatch.setenv("PATH_CONFIGS", str(tmp_path))
    monkeypatch.setenv("PATH_CONFIGS_BASELINE", str(tmp_path))
    monkeypatch.setenv("PATH_CADO_POLYNOMIALS", str(polynomials))
    monkeypatch.setattr(
        "rsa_estimator.pipeline.pipeline.load_config_from_cado_parameter_file",
        lambda path: {},
    )
    monkeypatch.setattr(
        "baseline.setup.load_config_from_cado_parameter_file",
        lambda path: {},
    )
    setup = setup_baseline if baseline else setup_pipeline
    result = setup(155, path_workdir_root_override=root)
    assert result.num_digits == 155
    assert result.path_cado_parameters == parameters / "params.c155"
    assert type(result).unserialize(result.workdir).memory_margin == 15
    content = next((result.workdir / "logs").glob("00_*.log")).read_text()
    config_kind = "baseline" if baseline else "pipeline"
    assert f"Loading the {config_kind} config" in content
    assert "Completed" in content
    with pytest.raises(FileExistsError):
        setup(155, path_workdir_root_override=root)
    assert len(list((result.workdir / "logs").glob("00_*.log"))) == 2
    assert any(
        "Failed" in path.read_text() for path in (result.workdir / "logs").glob("*.log")
    )


@pytest.mark.parametrize("baseline", [False, True])
def test_setup_requires_config_for_requested_digits(tmp_path, monkeypatch, baseline):
    from baseline.setup import setup_baseline
    from rsa_estimator.pipeline.pipeline import setup_pipeline

    variable = "PATH_CONFIGS_BASELINE" if baseline else "PATH_CONFIGS"
    monkeypatch.setenv(variable, str(tmp_path))
    (tmp_path / "240.json5").write_text("{}")
    setup = setup_baseline if baseline else setup_pipeline
    with pytest.raises(FileNotFoundError, match="250.json5"):
        setup(250, path_workdir_root_override=tmp_path / "workdir")


def test_invalid_level_restores_handlers(tmp_path, monkeypatch):
    parent = logging.getLogger("rsa_estimator")
    previous = parent.handlers[:]
    monkeypatch.setenv("RSA_ESTIMATOR_CONSOLE_LEVEL", "TYPO")

    @logged_step("01_bad_level")
    def runner(num_digits, path_workdir_root):
        pytest.fail("Invalid configuration must fail before computation")

    with pytest.raises(ValueError, match="Invalid logging level"):
        runner(155, tmp_path)
    assert parent.handlers == previous
