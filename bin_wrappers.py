import subprocess
import sys
from pathlib import Path

# Path to the build output directory relative to this file
_THIS_DIR = Path(__file__).resolve().parent
_BIN_DIR = (_THIS_DIR / "build").resolve()


def _run(cmd, *args, check=True, text=True, **kwargs):
    full_cmd = [str(_BIN_DIR / cmd), *map(str, args)]
    print(f"Running:{' '.join(full_cmd)}")

    proc = subprocess.Popen(
        full_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
        **kwargs,
    )

    out, err = proc.communicate()  # reads both pipes concurrently

    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err)

    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(
            proc.returncode, full_cmd, output=out, stderr=err
        )

    return subprocess.CompletedProcess(
        args=full_cmd, returncode=proc.returncode, stdout=out, stderr=err
    )


def polyselect(args):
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
    try:
        result = _run("polyselect/polyselect", *args)
        return result.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def polyselect_ropt(args):
    """The available parameters are the following:
    -A                    A-value (alternative to -area)
    -Bf                   algebraic smoothness bound (default 1.00e+07)
    -Bg                   rational smoothness bound (default 5.00e+06)
    -I                    I-value (alternative to -area)
    -alpha_bound          (alias -B) bound for computing alpha (default 2000)
    -area                 sieving area (default 1.00e+16)
    -boundmaxlognorm      Maximum lognorm. Used to compute bounds for rotations for the sieve stage of ropt
    -inputpolys           root-sieve the size-optimized polynomials given in this file
    -ropteffort           root-sieve effort (default 5)
    -t                    number of threads to use (default 1)
    -v                    (switch) verbose mode
    -verbose_flags        fine grained control on which messages get printed"""
    try:
        result = _run("polyselect/polyselect_ropt", *args)
        return result.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def score(inputfile):
    try:
        output = _run("polyselect/score", inputfile)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr
