import subprocess
import sys
from pathlib import Path

# Path to the build output directory relative to this file
_THIS_DIR = Path(__file__).resolve().parent
_BIN_DIR = (_THIS_DIR / "build").resolve()


def _run(cmd, *args, check=True, text=True, **kwargs):
    """Run a binary, mirror its output to the terminal, and capture it."""
    full_cmd = [str(_BIN_DIR / cmd), *map(str, args)]

    # Start process without capture_output=True
    proc = subprocess.Popen(
        full_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
        **kwargs,
    )

    captured_stdout = []
    captured_stderr = []

    assert proc.stdout
    assert proc.stderr

    # Read live
    for line in proc.stdout:
        # sys.stdout.write(line)
        captured_stdout.append(line)

    for line in proc.stderr:
        # sys.stderr.write(line)
        captured_stderr.append(line)

    proc.wait()

    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(
            proc.returncode,
            full_cmd,
            output="".join(captured_stdout),
            stderr="".join(captured_stderr),
        )

    # Return something similar to subprocess.CompletedProcess
    return subprocess.CompletedProcess(
        args=full_cmd,
        returncode=proc.returncode,
        stdout="".join(captured_stdout),
        stderr="".join(captured_stderr),
    )


def polyselect(N, degree, P, extra_flags=None):
    """
    ### Required

        -n                    (alias -N) (required, alias N) input number
        -degree               (alias -d) (required, alias d) polynomial degree
        -P                    (required) deg-1 coeff of g(x) has two prime factors in [P,2P]

    ### Variation of the ad
            -admax                maximal value for ad (+ 1)
        -admin                minimal value for ad (default 0)
        -incr                 (alias -i) increment of ad (default 60)
        -nq                   maximum number of special-q's considered
                   for each ad (default 1000)

    ### Output

        -keep                 number of polynomials kept (default 10)


    ### Perfs
            -s                    size-optimization effort (default 0)
        -sopteffort           size-optimization effort (default 0)
        -t                    number of threads to use (default 1)
        -F                    number of finer-grain threads to use (default 1)


    ### Utils
        -chronogram           store chronogram raw data to this file
        -maxtime              stop the search after maxtime seconds
        -q                    (switch) quiet mode
        -v                    (switch) verbose mode
        -verbose_flags        fine grained control on which messages get printed


    ### TODO: a comprendre
        -target_E             target E-value

    """
    extra_flags = extra_flags or []
    try:
        result = _run(
            "polyselect/polyselect", "-N", N, "-degree", degree, "-P", P, *extra_flags
        )
        return result.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def polyselect_ropt(inputfile, extra_flags=None):
    """ """
    extra_flags = extra_flags or []
    try:
        result = _run(
            "polyselect/polyselect_ropt", "-inputpolys", inputfile, *extra_flags
        )
        return result.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr
