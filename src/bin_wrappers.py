import subprocess
from pathlib import Path

# Path to the build output directory relative to this file
_THIS_DIR = Path(__file__).resolve().parent
_BIN_DIR = (_THIS_DIR / "../build").resolve()
_DEFAULT_STDERR_LOG_FILE = "/tmp/stderr_cado.log"


## if stdout or stderr are None, the corresponding stream is sent to DEVNULL
# If they are Paths, the parent folder should be created a priori
def _run(
    cmd,
    *args,
    check=True,
    text=True,
    echo_cmd=True,
    stdout=None,
    stderr=None,
    capture_output=False,
):
    # sanity check
    if capture_output:
        assert stdout is None and stderr is None
    full_cmd = [str(_BIN_DIR / cmd), *map(str, args)]
    if echo_cmd:
        print(f"Running: {' '.join(full_cmd)}")

    if not capture_output:
        if stdout is not None:
            if not stdout.parent.exists():
                raise FileNotFoundError(f"The directory {stdout.parent} does not exist")
            fp_stdout = open(stdout)
        else:
            fp_stdout = subprocess.DEVNULL

        if stderr is not None:
            if not stderr.parent.exists():
                raise FileNotFoundError(f"The directory {stderr.parent} does not exist")
            fp_stderr = open(stderr)
        else:
            # we set this default file to collect the outputs of logerr; This is useful for debugging.
            fp_stderr = open(_DEFAULT_STDERR_LOG_FILE)

    completed_process = subprocess.run(
        full_cmd,
        capture_output=capture_output,
        stdout=fp_stdout,
        stderr=fp_stderr,
        text=text,
        close_fds=True,
    )

    return completed_process


def polyselect(args, stdout=None):
    _run("polyselect/polyselect", *args, stdout=stdout)


def polyselect_ropt(args, stdout=None):
    _run("polyselect/polyselect_ropt", *args, stdout=stdout)


def score(inputfile, *extra_args):
    output = _run("polyselect/score", inputfile, *extra_args, capture_output=True)
    return output.stdout


def las(args_makefb, args_las):
    _run("sieve/makefb", *args_makefb)
    _run("sieve/las", *args_las)


def freerel(args):
    _run("sieve/freerel", *args)


def fake_rels(outfile, args_fake_rels):
    _run("sieve/fake_rels", *args_fake_rels, stdout=outfile)


def purge(path_log_file, args):
    completed_process = _run("filter/purge", *args, capture_output=True)
    with open(path_log_file, "w") as f:
        f.write(completed_process.stdout)
        f.write(completed_process.stderr)


def merge(args):
    _run("filter/merge", *args)


def replay(args):
    _run("filter/replay", *args)


def krylov(path_log_file, args):
    output = _run("linalg/bwc/krylov", *args, capture_output=True)
    stdout = output.stdout
    stderr = output.stderr
    with open(path_log_file, "w") as f:
        f.write(stdout)
        f.write(stderr)


def random_matrix(shape, args):
    _run("linalg/bwc/random_matrix", shape[0], shape[1], *args)


def mf_scan2(args):
    _run("linalg/bwc/mf_scan2", *args)
