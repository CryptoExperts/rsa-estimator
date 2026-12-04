"""Local LAS survivor production with a bounded set of finishbatch processes."""

from contextlib import ExitStack
import hashlib
import json
import logging
import os
from pathlib import Path
import resource
import shlex
import shutil
import signal
import subprocess
from time import perf_counter, sleep
from uuid import uuid4

from rsa_estimator.cado.paths import get_cado_build_dir
from rsa_estimator.cado.runner import build_cado_env, run_cado
from rsa_estimator.logging import get_cado_log_directories
from rsa_estimator.parsing.parse_one_sided_las import parse_one_sided_results
from .manifest import update_manifest

LOGGER = logging.getLogger(__name__)


def _launch(binary, args, stdout, stderr, env=None):
    command = [str(binary), *map(str, args)]
    LOGGER.info("Starting %s; stdout=%s; stderr=%s", binary.name, stdout, stderr)
    LOGGER.debug("Running: %s", shlex.join(command))
    if env is None:
        env = {**os.environ, "LC_ALL": "C"}
    with ExitStack() as stack:
        out = stack.enter_context(Path(stdout).open("w"))
        err = stack.enter_context(Path(stderr).open("w"))
        # Separate groups allow interruption to stop descendants as well.
        return subprocess.Popen(
            command,
            stdout=out,
            stderr=err,
            env=env,
            close_fds=True,
            start_new_session=True,
        )


def _stop_all(processes):
    processes = [process for process in processes if process.poll() is None]
    for process in processes:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = perf_counter() + 5
    for process in processes:
        try:
            process.wait(timeout=max(0, deadline - perf_counter()))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()


def _archive_cado_output(command, stdout, stderr):
    """Copy asynchronously produced CADO streams to the step-wide log folders."""
    stdout_dir, stderr_dir = get_cado_log_directories()
    stdout_dir.mkdir(parents=True, exist_ok=True)
    stderr_dir.mkdir(parents=True, exist_ok=True)
    identifier = f"{Path(command).name}_{uuid4().hex}.log"
    shutil.copyfile(stdout, stdout_dir / identifier)
    shutil.copyfile(stderr, stderr_dir / identifier)


def _check(process, stdout, stderr):
    _archive_cado_output(process.args[0], stdout, stderr)
    if process.returncode:
        LOGGER.error(
            "CADO process exited with %s; diagnostics: %s", process.returncode, stderr
        )
        raise subprocess.CalledProcessError(process.returncode, process.args)


def _measure_pipeline(build, las_args, finish_args, run_dir, workers):
    survivors = run_dir / "survivors"
    running = run_dir / "running"
    relations = run_dir / "rels"
    logs = run_dir / "logs"
    for directory in (survivors, running, relations, logs):
        directory.mkdir()
    active = {}
    relation_files = []
    worker_times = []
    launched = []
    las_stdout, las_stderr = logs / "las.out", logs / "las.err"
    env = build_cado_env(build)
    usage_start = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = perf_counter()
    try:
        las = _launch(build / "sieve/las", las_args, las_stdout, las_stderr, env=env)
        launched.append(las)
        las_wall = None
        while True:
            las_done = las.poll() is not None
            if las_done and las_wall is None:
                _check(las, las_stdout, las_stderr)
                las_wall = perf_counter() - started
            for process, (input_file, output_file, err, begin) in list(active.items()):
                if process.poll() is not None:
                    _check(process, output_file, err)
                    worker_times.append(
                        {"input": input_file.name, "wct_time": perf_counter() - begin}
                    )
                    input_file.unlink()
                    relation_files.append(output_file)
                    del active[process]
            pending = sorted(
                path
                for path in survivors.iterdir()
                if path.is_file() and not path.name.endswith(".part")
            )
            for path in pending[: max(0, workers - len(active))]:
                input_file = running / path.name
                path.rename(input_file)
                output_file = relations / f"{path.name}.rels"
                err = logs / f"{path.name}.err"
                begin = perf_counter()
                process = _launch(
                    build / "sieve/ecm/finishbatch",
                    finish_args(input_file),
                    output_file,
                    err,
                    env=env,
                )
                launched.append(process)
                active[process] = (input_file, output_file, err, begin)
            if las_done and not active and not any(survivors.iterdir()):
                break
            if las_done and any(
                path.name.endswith(".part") for path in survivors.iterdir()
            ):
                raise ValueError("LAS exited with incomplete survivor files")
            sleep(0.05)
        elapsed = perf_counter() - started
        usage_end = resource.getrusage(resource.RUSAGE_CHILDREN)
        timings = {
            "cpu_time": usage_end.ru_utime
            + usage_end.ru_stime
            - usage_start.ru_utime
            - usage_start.ru_stime,
            "wct_time": elapsed,
        }
        LOGGER.info(
            "One-sided benchmark finished in %.3fs (CPU %.3fs)",
            elapsed,
            timings["cpu_time"],
        )
        return (
            timings,
            relation_files,
            {"las_wct_time": las_wall, "finishbatch_jobs": worker_times},
        )
    except BaseException:
        LOGGER.exception(
            "One-sided benchmark failed; artifacts retained at %s", run_dir
        )
        raise
    finally:
        _stop_all(launched)


def _cache_identity(poly_file, settings, build):
    digest = hashlib.sha256()
    with Path(poly_file).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    digest.update(json.dumps(settings, sort_keys=True).encode())
    for name in (
        "sieve/las",
        "sieve/makefb",
        "sieve/ecm/precompbatch",
        "sieve/ecm/finishbatch",
    ):
        binary = build / name
        stat = binary.stat()
        digest.update(f"{binary.resolve()}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    return digest.hexdigest()


def run_one_sided_las_on_block(config, q0, q1, *, path_polynomial=None):
    """Prepare, measure, and append one-sided results to the existing LAS manifest."""
    if int(q0) != q0 or int(q1) != q1:
        raise ValueError("Special-q bounds must be integers")
    q0, q1 = int(q0), int(q1)
    if q0 <= 0 or q0 >= q1:
        LOGGER.info("Skipping one-sided benchmark: empty or disabled q interval")
        return None
    if path_polynomial is None:
        path_polynomial = config.path_forged_poly
    settings = config.cado_configs.config_las.one_sided_config()
    workers = getattr(config, "nb_finishbatch", 6)
    threads = getattr(config, "finishbatch_threads", 8)
    filesize = getattr(config, "batch_print_survivors_filesize", 10000000)
    samples = config.n_special_q
    for name, value in (
        ("nb_finishbatch", workers),
        ("finishbatch_threads", threads),
        ("n_special_q", samples),
        ("batch_print_survivors_filesize", filesize),
    ):
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
    margin = getattr(config, "memory_margin", 55)
    build = get_cado_build_dir()
    effective = dict(vars(settings))
    identity = _cache_identity(path_polynomial, effective, build)
    base = Path(config.path_folder_las) / "one_sided"
    cache = base / "cache" / identity
    cache.mkdir(parents=True, exist_ok=True)
    batchfiles = [cache / "batch0", cache / "batch1"]
    fb = cache / "factor_base.fb1.gz"
    fbc = cache / "factor_base.fbc"
    ready = cache / "ready.json"
    artifacts = [*batchfiles, fb, fbc]
    # CADO deliberately writes no batch file for an empty prime product:
    # create_batch_file returns successfully when 2**batchlpb <= lim.
    required_artifacts = [fb, fbc] + [
        batchfiles[side]
        for side in (0, 1)
        if (1 << getattr(settings, f"batchlpb{side}")) > getattr(settings, f"lim{side}")
    ]
    if not ready.exists() or not all(path.is_file() for path in required_artifacts):
        # Partial products from a failed preparation must never be reused.
        ready.unlink(missing_ok=True)
        for path in artifacts:
            path.unlink(missing_ok=True)
        run_cado(
            "sieve/ecm/precompbatch",
            *settings.compile_command_precompbatch(
                path_polynomial, batchfiles, threads
            ),
            stdout=cache / "precompbatch.out",
            stderr=cache / "precompbatch.err",
        )
        run_cado(
            "sieve/makefb",
            *settings.compile_command_makefb(path_polynomial, fb),
            stdout=cache / "makefb.out",
            stderr=cache / "makefb.err",
        )
        warmup = settings.compile_command_one_sided_las(
            path_polynomial,
            fb,
            fbc,
            None,
            q0,
            q1,
            samples,
            margin,
            filesize,
            warmup=True,
        )
        run_cado(
            "sieve/las",
            *warmup,
            stdout=cache / "warmup.out",
            stderr=cache / "warmup.err",
        )
        missing = [path.name for path in required_artifacts if not path.is_file()]
        if missing:
            raise ValueError(
                f"One-sided preparation is missing required cache products at {cache}: "
                + ", ".join(missing)
            )
        ready.write_text(
            json.dumps({"parameters": effective, "cache_identity": identity}, indent=2)
        )
    run_dir = base / f"run_{q0}_{q1}_{uuid4().hex}"
    run_dir.mkdir()
    las_args = settings.compile_command_one_sided_las(
        path_polynomial,
        fb,
        fbc,
        run_dir / "survivors/surv",
        q0,
        q1,
        samples,
        margin,
        filesize,
    )

    def finish_args(input_file):
        return settings.compile_command_finishbatch(
            path_polynomial, batchfiles, input_file, threads
        )

    timings, relation_files, phases = _measure_pipeline(
        build, las_args, finish_args, run_dir, workers
    )
    data = parse_one_sided_results(run_dir / "logs/las.out", relation_files)
    metadata = {
        "q0": q0,
        "q1": q1,
        "n_samples": samples,
        "parameters": effective,
        "nb_finishbatch": workers,
        "finishbatch_threads": threads,
        "memory_margin": margin,
        "cache_identity": identity,
        "run_directory": str(run_dir),
        **phases,
    }
    update_manifest(
        config,
        "las",
        dict={
            "timings_rusage_one_sided": timings,
            "relations_one_sided": data,
            "one_sided_metadata": metadata,
        },
    )
    return timings, data
