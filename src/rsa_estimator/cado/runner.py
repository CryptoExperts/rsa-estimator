import logging
import os
import resource
import shlex
import shutil
import subprocess
import tempfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from rsa_estimator.logging import get_cado_log_directories

from .paths import get_cado_build_dir

LOGGER = logging.getLogger(__name__)


def _command_log_paths(cmd: str | Path) -> tuple[Path, Path]:
    """Create distinct central stdout and stderr log paths for one command."""
    stdout_dir, stderr_dir = get_cado_log_directories()
    stdout_dir.mkdir(parents=True, exist_ok=True)
    stderr_dir.mkdir(parents=True, exist_ok=True)
    command_name = Path(cmd).name.replace("/", "_").replace(" ", "_")
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    filename = f"{command_name}_{timestamp}_{uuid4().hex}.log"
    return stdout_dir / filename, stderr_dir / filename


def _copy_file(source, destination: Path, mode: str = "wb") -> None:
    source.flush()
    source.seek(0)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open(mode) as output:
        shutil.copyfileobj(source, output)


def _write_captured_output(output, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if output is None:
        destination.write_bytes(b"")
    elif isinstance(output, bytes):
        destination.write_bytes(output)
    else:
        destination.write_text(output, encoding="utf-8")


def build_cado_env(bin_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    lib_subdirs = (
        bin_dir / "utils",
        bin_dir / "polyselect",
        bin_dir / "sieve",
        bin_dir / "sieve" / "ecm",
        bin_dir / "linalg" / "bwc",
        bin_dir / "linalg" / "bblas",
    )
    extra_ld = [str(d) for d in lib_subdirs if d.is_dir()]
    if extra_ld:
        cur = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = ":".join(extra_ld + ([cur] if cur else []))
    return env


def run_cado(
    cmd: str | Path,
    *args,
    absolute_cmd: bool = False,
    check: bool = True,
    text: bool = True,
    echo_cmd: bool = True,
    stdout: Path | None = None,
    stderr: Path | None = None,
    capture_output: bool = False,
    append_stdout: bool = False,
    log_output: bool = True,
    log_stdout: bool | None = None,
    log_stderr: bool | None = None,
):
    if capture_output and (stdout is not None or stderr is not None):
        raise ValueError(
            "stdout and stderr cannot be specified with capture_output=True"
        )

    if log_stdout is None:
        log_stdout = log_output
    if log_stderr is None:
        log_stderr = log_output

    bin_dir = get_cado_build_dir()
    executable = str(cmd) if absolute_cmd else str(bin_dir / cmd)
    full_cmd = [executable, *(str(arg) for arg in args)]
    cado_stdout_log = cado_stderr_log = None
    if log_stdout or log_stderr:
        cado_stdout_log, cado_stderr_log = _command_log_paths(cmd)

    if echo_cmd:
        LOGGER.info("Running CADO command: %s", cmd)
        LOGGER.debug("Running: %s", shlex.join(full_cmd))
    if log_stdout:
        stdout_description = (
            cado_stdout_log if stdout is None else f"{stdout} (copy: {cado_stdout_log})"
        )
    else:
        stdout_description = "captured" if capture_output else (stdout or "discarded")
    if log_stderr:
        stderr_description = (
            cado_stderr_log if stderr is None else f"{stderr} (copy: {cado_stderr_log})"
        )
    else:
        stderr_description = "captured" if capture_output else (stderr or "discarded")
    if echo_cmd:
        LOGGER.debug(
            "CADO output: stdout=%s; stderr=%s", stdout_description, stderr_description
        )

    diagnostic_start = perf_counter()
    env = build_cado_env(bin_dir)
    wct_start = perf_counter()
    usage_start = resource.getrusage(resource.RUSAGE_CHILDREN)

    try:
        with ExitStack() as stack:
            if capture_output:
                try:
                    completed_process = subprocess.run(
                        full_cmd,
                        check=check,
                        capture_output=True,
                        text=text,
                        close_fds=True,
                        env=env,
                    )
                except subprocess.CalledProcessError as exc:
                    if log_stdout:
                        _write_captured_output(exc.stdout, cado_stdout_log)
                    if log_stderr:
                        _write_captured_output(exc.stderr, cado_stderr_log)
                    raise
                if log_stdout:
                    _write_captured_output(completed_process.stdout, cado_stdout_log)
                if log_stderr:
                    _write_captured_output(completed_process.stderr, cado_stderr_log)
            else:
                if log_stdout:
                    stdout_target = (
                        stack.enter_context(cado_stdout_log.open("wb"))
                        if stdout is None
                        else stack.enter_context(
                            tempfile.TemporaryFile(
                                mode="w+b", dir=cado_stdout_log.parent
                            )
                        )
                    )
                else:
                    stdout_target = (
                        subprocess.DEVNULL
                        if stdout is None
                        else stack.enter_context(
                            open(stdout, "a" if append_stdout else "w")
                        )
                    )
                if log_stderr:
                    stderr_target = (
                        stack.enter_context(cado_stderr_log.open("wb"))
                        if stderr is None
                        else stack.enter_context(
                            tempfile.TemporaryFile(
                                mode="w+b", dir=cado_stderr_log.parent
                            )
                        )
                    )
                else:
                    stderr_target = (
                        subprocess.DEVNULL
                        if stderr is None
                        else stack.enter_context(open(stderr, "w"))
                    )
                try:
                    completed_process = subprocess.run(
                        full_cmd,
                        check=check,
                        stdout=stdout_target,
                        stderr=stderr_target,
                        text=text,
                        close_fds=True,
                        env=env,
                    )
                finally:
                    if log_stdout and stdout is not None:
                        _copy_file(
                            stdout_target,
                            stdout,
                            "ab" if append_stdout else "wb",
                        )
                        _copy_file(stdout_target, cado_stdout_log)
                    if log_stderr and stderr is not None:
                        _copy_file(stderr_target, stderr)
                        _copy_file(stderr_target, cado_stderr_log)

        usage_stop = resource.getrusage(resource.RUSAGE_CHILDREN)
        times = {
            "cpu_time": (
                usage_stop.ru_utime
                + usage_stop.ru_stime
                - usage_start.ru_utime
                - usage_start.ru_stime
            ),
            "wct_time": perf_counter() - wct_start,
        }
        if echo_cmd:
            LOGGER.info(
                "CADO command %s finished with return code %s in %.3f seconds (CPU %.3f seconds)",
                cmd,
                completed_process.returncode,
                times["wct_time"],
                times["cpu_time"],
            )
        if completed_process.returncode != 0:
            LOGGER.warning(
                "CADO command %s returned %s; stdout=%s; stderr=%s",
                cmd,
                completed_process.returncode,
                stdout_description,
                stderr_description,
            )
        return completed_process, times
    except subprocess.CalledProcessError as exc:
        LOGGER.error(
            "CADO command %s failed with return code %s after %.3f seconds; stdout=%s; stderr=%s",
            cmd,
            exc.returncode,
            perf_counter() - diagnostic_start,
            stdout_description,
            stderr_description,
        )
        raise
