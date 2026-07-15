import subprocess
import logging
from pathlib import Path

from .paths import get_cado_build_dir

DEFAULT_STDERR_LOG_FILE = Path("/tmp/stderr_cado.log")
LOGGER = logging.getLogger(__name__)

def run_cado(
    cmd: str,
    *args,
    check: bool = True,
    text: bool = True,
    echo_cmd: bool = True,
    stdout: Path | None = None,
    stderr: Path | None = None,
    capture_output: bool = False,
):
    if capture_output:
        assert stdout is None and stderr is None

    bin_dir = get_cado_build_dir()
    full_cmd = [str(bin_dir / cmd), *map(str, args)]

    if echo_cmd:
        LOGGER.info(f"Running: {' '.join(full_cmd)}")

    if capture_output:
        return subprocess.run(
            full_cmd,
            check=check,
            capture_output=True,
            text=text,
            close_fds=True,
        )

    fp_stdout = open(stdout, "w") if stdout is not None else subprocess.DEVNULL
    fp_stderr = open(stderr or DEFAULT_STDERR_LOG_FILE, "w")

    try:
        return subprocess.run(
            full_cmd,
            check=check,
            stdout=fp_stdout,
            stderr=fp_stderr,
            text=text,
            close_fds=True,
        )
    finally:
        if fp_stdout is not subprocess.DEVNULL:
            fp_stdout.close()
        fp_stderr.close()
