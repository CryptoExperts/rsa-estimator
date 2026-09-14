import logging
import subprocess
import resource
from time import perf_counter
from pathlib import Path

from .paths import get_cado_build_dir

DEFAULT_STDERR_LOG_FILE = Path("/tmp/stderr_cado.log")
LOGGER = logging.getLogger(__name__)

def run_cado(
    cmd: str,
    *args,
    absolute_cmd=False,
    check: bool = True,
    text: bool = True,
    echo_cmd: bool = True,
    stdout: Path | None = None,
    stderr: Path | None = None,
    capture_output: bool = False,
    append_stdout=False
):
    if capture_output:
        assert stdout is None and stderr is None

    bin_dir = get_cado_build_dir()
    if absolute_cmd:
        full_cmd = [cmd, *map(str, args)]
    else:
        full_cmd = [str(bin_dir / cmd), *map(str, args)]

    if echo_cmd:
        LOGGER.info(f"Running: {' '.join(full_cmd)}")

    wct_start = perf_counter()
    resource_usage_start = resource.getrusage(resource.RUSAGE_CHILDREN)
    if capture_output:
        completed_process = subprocess.run(
            full_cmd,
            check=check,
            capture_output=True,
            text=text,
            close_fds=True,
        )
    else:
        fp_stdout = open(stdout, "a" if append_stdout else "w") if stdout is not None else subprocess.DEVNULL
        fp_stderr = open(stderr or DEFAULT_STDERR_LOG_FILE, "w")

        completed_process = subprocess.run(
            full_cmd,
            check=check,
            stdout=fp_stdout,
            stderr=fp_stderr,
            text=text,
            close_fds=True,
        )
    resource_usage_stop = resource.getrusage(resource.RUSAGE_CHILDREN)
    wct_stop = perf_counter()

    times = {
        "cpu_time" : resource_usage_stop.ru_utime + resource_usage_stop.ru_stime - resource_usage_start.ru_utime + resource_usage_start.ru_stime,
        "wct_time" : wct_stop - wct_start
    }
    return completed_process, times
