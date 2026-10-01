import os
import resource
import logging
from pathlib import Path
import subprocess
import shlex
import tempfile
from .paths import get_cado_build_dir

from contextlib import ExitStack
from pathlib import Path
from time import perf_counter


DEFAULT_STDERR_LOG_FILE = Path("/tmp/stderr_cado.log")
LOGGER = logging.getLogger(__name__)



DOCKER_CONTAINER = "buster-cado"

HOST_MOUNT_ROOT = Path(
    "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator"
)

# Your mount uses the same path inside and outside Docker.
DOCKER_MOUNT_ROOT = HOST_MOUNT_ROOT

# Replace this with the actual build directory inside the image.
DOCKER_CADO_BUILD_DIR = Path("/home/nicolas/cado-nfs/build/buildkitsandbox")


def _to_docker_path(path: Path) -> Path:
    host_path = path.expanduser().resolve()

    try:
        relative_path = host_path.relative_to(HOST_MOUNT_ROOT)
    except ValueError as exc:
        raise ValueError(
            f"{host_path} is outside the mounted directory "
            f"{HOST_MOUNT_ROOT}"
        ) from exc

    return DOCKER_MOUNT_ROOT / relative_path


def _prepare_arg(arg, *, in_docker: bool) -> str:
    if isinstance(arg, Path):
        return str(_to_docker_path(arg) if in_docker else arg)

    return str(arg)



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
    in_docker: bool = False,
):
    if capture_output and (stdout is not None or stderr is not None):
        raise ValueError(
            "stdout and stderr cannot be specified with capture_output=True"
        )

    bin_dir = (
        DOCKER_CADO_BUILD_DIR
        if in_docker
        else get_cado_build_dir()
    )

    if absolute_cmd:
        executable = str(cmd)
    else:
        executable = str(bin_dir / cmd)

    command_args = [
        _prepare_arg(arg, in_docker=in_docker)
        for arg in args
    ]

    cado_cmd = [executable, *command_args]
    timing_path: Path | None = None

    if in_docker:
        fd, timing_name = tempfile.mkstemp(
            prefix=".cado-time-",
            dir=HOST_MOUNT_ROOT,
            text=True,
        )
        os.close(fd)

        timing_path = Path(timing_name)
        docker_timing_path = _to_docker_path(timing_path)

        full_cmd = [
            "docker",
            "exec",
            "-e",
            "LC_ALL=C",
            DOCKER_CONTAINER,
            "/usr/bin/time",
            "-f",
            "%e %U %S",
            "-o",
            str(docker_timing_path),
            "--",
            *cado_cmd,
        ]
    else:
        full_cmd = cado_cmd

    if echo_cmd:
        LOGGER.info("Running CADO command: %s", cmd)
        LOGGER.debug("Running: %s", shlex.join(full_cmd))

    LOGGER.debug(
        "CADO output: stdout=%s; stderr=%s",
        "captured" if capture_output else (stdout or "discarded"),
        "captured" if capture_output else (stderr or DEFAULT_STDERR_LOG_FILE),
    )
    diagnostic_start = perf_counter()

    env = os.environ.copy()
    env["LC_ALL"] = "C"

    if not in_docker:
        wct_start = perf_counter()
        usage_start = resource.getrusage(resource.RUSAGE_CHILDREN)

    try:
        with ExitStack() as stack:
            if capture_output:
                completed_process = subprocess.run(
                    full_cmd,
                    check=check,
                    capture_output=True,
                    text=text,
                    close_fds=True,
                    env=env,
                )
            else:
                if stdout is None:
                    stdout_target = subprocess.DEVNULL
                else:
                    stdout_target = stack.enter_context(
                        open(
                            stdout,
                            "a" if append_stdout else "w",
                        )
                    )

                stderr_target = stack.enter_context(
                    open(
                        stderr or DEFAULT_STDERR_LOG_FILE,
                        "w",
                    )
                )

                completed_process = subprocess.run(
                    full_cmd,
                    check=check,
                    stdout=stdout_target,
                    stderr=stderr_target,
                    text=text,
                    close_fds=True,
                    env=env,
                )

        if in_docker:
            elapsed, user_cpu, system_cpu = map(
                float,
                timing_path.read_text().split(),
            )

            times = {
                "cpu_time": user_cpu + system_cpu,
                "wct_time": elapsed,
            }
        else:
            usage_stop = resource.getrusage(
                resource.RUSAGE_CHILDREN
            )
            wct_stop = perf_counter()

            times = {
                "cpu_time": (
                    usage_stop.ru_utime
                    + usage_stop.ru_stime
                    - usage_start.ru_utime
                    - usage_start.ru_stime
                ),
                "wct_time": wct_stop - wct_start,
            }

        LOGGER.info(
            "CADO command %s finished with return code %s in %.3f seconds (CPU %.3f seconds)",
            cmd, completed_process.returncode, times["wct_time"], times["cpu_time"],
        )
        if completed_process.returncode != 0:
            LOGGER.warning(
                "CADO command %s returned %s; stdout=%s; stderr=%s",
                cmd, completed_process.returncode,
                "captured" if capture_output else (stdout or "discarded"),
                "captured" if capture_output else (stderr or DEFAULT_STDERR_LOG_FILE),
            )
        return completed_process, times

    except subprocess.CalledProcessError as exc:
        LOGGER.error(
            "CADO command %s failed with return code %s after %.3f seconds; stdout=%s; stderr=%s",
            cmd, exc.returncode, perf_counter() - diagnostic_start,
            "captured" if capture_output else (stdout or "discarded"),
            "captured" if capture_output else (stderr or DEFAULT_STDERR_LOG_FILE),
        )
        raise

    finally:
        if timing_path is not None:
            timing_path.unlink(missing_ok=True)
