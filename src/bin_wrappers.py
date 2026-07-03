import subprocess
import sys
from pathlib import Path

# Path to the build output directory relative to this file
_THIS_DIR = Path(__file__).resolve().parent
_BIN_DIR = (_THIS_DIR / "../build").resolve()


def _run(cmd, *args, check=True, text=True, echo=True, echo_cmd=True, **kwargs):
    import io
    import threading

    full_cmd = [str(_BIN_DIR / cmd), *map(str, args)]
    if echo_cmd:
        print(f"Running: {' '.join(full_cmd)}")

    proc = subprocess.Popen(
        full_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=text,
        **kwargs,
    )

    out_buf = io.StringIO() if text else io.BytesIO()
    err_buf = io.StringIO() if text else io.BytesIO()

    def _forward(stream, target, buffer, echo_stream):
        try:
            while True:
                chunk = stream.readline()
                if not chunk:
                    break
                buffer.write(chunk)
                if echo_stream:
                    target.write(chunk)
                    target.flush()
        finally:
            stream.close()

    t_out = threading.Thread(
        target=_forward, args=(proc.stdout, sys.stdout, out_buf, echo)
    )
    t_err = threading.Thread(
        target=_forward, args=(proc.stderr, sys.stderr, err_buf, echo)
    )

    t_out.start()
    t_err.start()

    t_out.join()
    t_err.join()

    proc.wait()

    out = out_buf.getvalue()
    err = err_buf.getvalue()

    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(
            proc.returncode, full_cmd, output=out, stderr=err
        )

    return subprocess.CompletedProcess(
        args=full_cmd,
        returncode=proc.returncode,
        stdout=out,
        stderr=err,
    )


def polyselect(args, echo=True):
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

    """
    try:
        result = _run("polyselect/polyselect", *args, echo=echo)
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


def score(inputfile, *extra_args):
    try:
        output = _run("polyselect/score", inputfile, *extra_args)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def las(args_makefb, args_las):
    try:
        _ = _run("sieve/makefb", *args_makefb)
        output = _run("sieve/las", *args_las)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def freerel(args):
    try:
        _ = _run("sieve/freerel", *args, echo=False)
    except subprocess.CalledProcessError as e:
        return e.stderr


def fake_rels(outfile, args_fake_rels):
    try:
        output = _run("sieve/fake_rels", *args_fake_rels, echo=False)
        with open(outfile, "w") as f:
            f.write(output.stdout)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def purge(path_log_file, args):
    try:
        output = _run("filter/purge", echo=False, *args)
        stdout = output.stdout
        stderr = output.stderr
    except subprocess.CalledProcessError as e:
        stdout = e.output or ""
        stderr = e.stderr or ""
    with open(path_log_file, "w") as f:
        f.write(stdout)
        f.write(stderr)


def merge(args):
    try:
        output = _run("filter/merge", echo=False, *args)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def replay(args):
    try:
        output = _run("filter/replay", echo=False, *args)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def krylov(path_log_file, args):
    try:
        output = _run("linalg/bwc/krylov", *args)
        stdout = output.stdout
        stderr = output.stderr
    except subprocess.CalledProcessError as e:
        stdout = e.output or ""
        stderr = e.stderr or ""
    with open(path_log_file, "w") as f:
        f.write(stdout)
        f.write(stderr)


def random_matrix(shape, args):
    try:
        output = _run("linalg/bwc/random_matrix", shape[0], shape[1], *args)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr


def mf_scan2(args):
    try:
        output = _run("linalg/bwc/mf_scan2", *args)
        return output.stdout
    except subprocess.CalledProcessError as e:
        return e.stderr
