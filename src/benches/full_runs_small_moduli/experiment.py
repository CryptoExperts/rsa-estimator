"""Run the small-moduli comparisons and render their analysis notebook."""

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

import pyjson5

BENCHMARK = Path(__file__).resolve().parent
REPO_ROOT = BENCHMARK.parents[2]
SIZES = tuple(range(105, 166, 5))
NOTEBOOK = BENCHMARK / "notebook" / "Untitled.ipynb"


def prepare_run(sizes, build_dir, threads):
    polynomials = BENCHMARK / "reference_polynomials"
    parameters = BENCHMARK / "reference_parameters"
    for size in sizes:
        for path in (polynomials / f"c{size}.poly", parameters / f"params.c{size}"):
            if not path.is_file():
                raise FileNotFoundError(f"Missing benchmark input: {path}")

    results = REPO_ROOT / "reproducibility_results"
    results.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="full_runs_small_moduli-", dir=results))
    pipeline = pyjson5.loads((BENCHMARK / "pipeline_config.json5").read_text())
    baseline = pyjson5.loads((BENCHMARK / "baseline_config.json5").read_text())
    baseline.setdefault("n_special_q", pipeline["n_special_q"])
    for folder, config in (("configs", pipeline), ("baseline_configs", baseline)):
        config_dir = run / folder
        config_dir.mkdir()
        config["n_threads"] = (
            threads
            if threads is not None
            else min(config["n_threads"], os.process_cpu_count() or 1)
        )
        # Numeric placement also works with CADO builds without hwloc.
        config["las_threads"] = config["n_threads"]
        for size in sizes:
            (config_dir / f"{size}.json5").write_text(
                json.dumps(config, indent=2) + "\n"
            )

    (run / "sizes.manifest").write_text(json.dumps({"sizes": sizes}) + "\n")
    variables = {
        "CADO_BUILD_DIR": build_dir,
        "PATH_WORKDIR": run,
        "PATH_CONFIGS": run / "configs",
        "PATH_CONFIGS_BASELINE": run / "baseline_configs",
        "PATH_CADO_POLYNOMIALS": polynomials,
        "PATH_CADO_PARAMETERS": parameters,
    }
    (run / ".env").write_text(
        "".join(f"{key}={value}\n" for key, value in variables.items())
    )
    return run


def run_logged(command, logfile, env):
    with logfile.open("a", encoding="utf-8") as log:
        print(f"$ {shlex.join(command)}", file=log, flush=True)
        with subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
        ) as process:
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            if process.wait():
                raise subprocess.CalledProcessError(process.returncode, command)


def render_notebook(run):
    env_file = run / ".env"
    if not env_file.is_file() or not (run / "sizes.manifest").is_file():
        raise FileNotFoundError(f"Expected .env and sizes.manifest under {run}")
    env = os.environ.copy()
    # uv gives inherited variables precedence over values in the env file.
    env.pop("PATH_WORKDIR", None)
    env.pop("CADO_BUILD_DIR", None)
    env.pop("MPLBACKEND", None)
    run_logged(
        [
            "uv",
            "run",
            "--locked",
            "--group",
            "notebook",
            "--env-file",
            str(env_file),
            "jupyter",
            "nbconvert",
            "--to",
            "notebook",
            "--execute",
            "--output-dir",
            str(run),
            "--output",
            "analysis.executed.ipynb",
            "--ExecutePreprocessor.timeout=600",
            str(NOTEBOOK),
        ],
        run / "notebook.log",
        env,
    )


def collect_all_data():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sizes", type=int, nargs="*", metavar="SIZE")
    parser.add_argument(
        "--threads",
        type=int,
        help="Override the thread count in both benchmark configs",
    )
    parser.add_argument(
        "--notebook-only",
        type=Path,
        metavar="RUN_DIR",
        help="Render the notebook again from an existing run",
    )
    args = parser.parse_args()
    if args.threads is not None and args.threads < 1:
        parser.error("--threads must be a positive integer")
    if args.notebook_only is not None and (args.sizes or args.threads is not None):
        parser.error("--notebook-only is incompatible with sizes or --threads")

    try:
        if args.notebook_only is not None:
            run = args.notebook_only.resolve()
        else:
            sizes = list(dict.fromkeys(args.sizes or SIZES))
            if unsupported := sorted(set(sizes) - set(SIZES)):
                parser.error(
                    f"unsupported sizes: {unsupported}; supported: {list(SIZES)}"
                )
            build = os.environ.get("CADO_BUILD_DIR")
            if not build:
                parser.error("CADO_BUILD_DIR is missing; run ./install.sh first")
            build_dir = Path(build).expanduser().resolve()
            for binary in ("polyselect/polyselect", "sieve/fake_rels"):
                if not os.access(build_dir / binary, os.X_OK):
                    parser.error(
                        f"CADO-NFS binary {binary} is missing from {build_dir}; rerun ./install.sh"
                    )
            run = prepare_run(sizes, build_dir, args.threads)
            print(f"Results: {run}", flush=True)

            env = dict(os.environ, MPLBACKEND="Agg", PYTHONUNBUFFERED="1")
            for key in ("PATH_HINT_TABLES", "PATH_THEORY_DATA"):
                env.pop(key, None)
            for size in sizes:
                run_logged(
                    [
                        "make",
                        "comparison",
                        f"NUM_DIGITS={size}",
                        "N_CANDIDATES=1",
                        f"ENV_FILE={run / '.env'}",
                        'UV_RUN=uv run --locked --env-file "$(ENV_FILE)"',
                    ],
                    run / "benchmark.log",
                    env,
                )

        render_notebook(run)
        print(f"Notebook: {run / 'analysis.executed.ipynb'}", flush=True)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Small-moduli benchmark failed: {error}", file=sys.stderr)
        return 1
    return 0
