import os
from subprocess import CalledProcessError

from .paths import get_cado_build_dir
from .runner import run_cado


def polyselect(args, stdout=None):
    run_cado("polyselect/polyselect", *args, stdout=stdout)


def polyselect_ropt(args, stdout=None):
    run_cado("polyselect/polyselect_ropt", *args, stdout=stdout)


def score(inputfile, echo_cmd=False, *extra_args):
    output, _ = run_cado(
        "polyselect/score",
        "--full",
        inputfile,
        *extra_args,
        capture_output=True,
        echo_cmd=echo_cmd,
        log_output=False,
    )
    return output.stdout


def alpha(inputfile, echo_cmd=False, *extra_args):
    output, _ = run_cado(
        "polyselect/alpha",
        "-poly",
        inputfile,
        *extra_args,
        capture_output=True,
        echo_cmd=echo_cmd,
        log_output=False,
    )
    return output.stdout


def makefb(args_makefb):
    run_cado("sieve/makefb", *args_makefb)


def las(args_las):
    _, timings = run_cado("sieve/las", *args_las)
    return timings


def freerel(args):
    run_cado("sieve/freerel", *args)


def fake_rels(outfile, args_fake_rels):
    run_cado(
        "sieve/fake_rels",
        *args_fake_rels,
        stdout=outfile,
        log_output=False,
        log_stderr=True,
    )


class PurgeError(Exception):
    """Purge failed or did not produce usable results."""

    def __init__(self, subprocess_error):
        self.subprocess_error = subprocess_error
        super().__init__(f"Error during purge: {subprocess_error}")


def purge(path_log_file, args):
    try:
        completed_process, _ = run_cado("filter/purge", *args, capture_output=True)
        with open(path_log_file, "w") as f:
            f.write(completed_process.stdout)
            f.write(completed_process.stderr)
    except CalledProcessError as e:
        with open(path_log_file, "w") as f:
            f.write(e.stdout or "")
            f.write(e.stderr or "")
        raise PurgeError(e) from e


def merge(args):
    run_cado("filter/merge", *args)


def replay(args):
    run_cado("filter/replay", *args)


def dispatch(args):
    run_cado("linalg/bwc/dispatch", *args)


def krylov(path_log_file, args):
    output, _ = run_cado("linalg/bwc/krylov", *args, capture_output=True)
    stdout = output.stdout
    stderr = output.stderr
    with open(path_log_file, "w") as f:
        f.write(stdout)
        f.write(stderr)


def random_matrix(args):
    run_cado("linalg/bwc/random_matrix", *args)


def mf_scan2(args):
    run_cado("linalg/bwc/mf_scan2", *args)


def bwc_pl(args, stdout):
    os.putenv("BWC_BINDIR", get_cado_build_dir() / "linalg" / "bwc")
    args = [str(get_cado_build_dir() / "linalg/bwc/bwc.pl"), ":complete"] + args
    _, timings = run_cado("/usr/bin/perl", *args, absolute_cmd=True, stdout=stdout)
    return timings
