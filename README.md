# RSA estimator

## Install

Clone this repository and open a terminal at its root. You need:

- Git, Bash, GNU Make, and CMake.
- A C99/C++20 toolchain and the CADO-NFS build dependencies, including GMP
  development headers. See the [CADO-NFS build instructions](cado-nfs/README.md)
  once the submodule is available.
- [uv](https://docs.astral.sh/uv/), which creates the estimator's Python 3.13
  environment.

Run:

```bash
./install.sh
# Or limit the CADO build to four parallel jobs:
./install.sh 4
```

This installation script pulls the cado-nfs code from the corresponding fork, compiles it and build the python environment. Because cado-NFS is trated as a submodule, it is possible to add the original projcect (link) as a remote and merge the last modification to keep the tool updated



## Configure your environment

The installer creates a `.env` file at the repository root. Run Make from
that directory so relative paths resolve correctly.

To use the bundled record inputs, add these settings to `.env`:

```dotenv
PATH_WORKDIR=workdir
PATH_CONFIGS=src/benches/records/configs
PATH_CONFIGS_BASELINE=src/benches/records/baseline_configs
PATH_CADO_POLYNOMIALS=src/benches/records/reference_polynomials
PATH_CADO_PARAMETERS=src/benches/records/reference_parameters
```

| Variable | When to set it |
| --- | --- |
| `CADO_BUILD_DIR` | Required. The installer sets it to the directory containing the CADO-NFS binaries. |
| `PATH_WORKDIR` | Directory for results, logs, and reports. Use a fresh directory for an independent run. |
| `PATH_CONFIGS` | Estimator config directory. For example, `NUM_DIGITS=240` selects `240.json5` from this directory. |
| `PATH_CONFIGS_BASELINE` | Baseline config directory, using the same filename convention. Required for baseline and comparison runs. |
| `PATH_CADO_POLYNOMIALS` | Directory containing reference polynomials named `c<NUM_DIGITS>.poly`. Required for the baseline and for estimator runs that load a reference polynomial. |
| `PATH_CADO_PARAMETERS` | Directory containing `params.c<NUM_DIGITS>`. If unset, setup uses `parameters/factor/` in the CADO-NFS source checkout associated with `CADO_BUILD_DIR`. Set it explicitly to use benchmark-specific parameters. |
| `PATH_HINT_TABLES` | Optional directory of LAS hint tables named `rsa<NUM_DIGITS>.hint`. Omit it to run without hints. |
| `PATH_THEORY_DATA` | Optional directory of published metrics named `<NUM_DIGITS>.json`. Reports default to the bundled record data. |
| `RSA_ESTIMATOR_CONSOLE_LEVEL`, `RSA_ESTIMATOR_FILE_LEVEL` | Optional log levels. The defaults are `INFO` on the console and `DEBUG` in files. |
| `NO_COLOR` | Optional. Set it to disable colored console logs. |

`NUM_DIGITS`, `N_CANDIDATES`, and `CANDIDATE_RANKING` are normally passed on
the Make command line. `N_CANDIDATES` defaults to `1`. For multiple
candidates, `CANDIDATE_RANKING` accepts `reference` (closest to the reference
polynomial's Murphy E, the Make default) or `highest` (highest Murphy E).

## Run the estimator

Run these commands from the repository root with `.env` configured.
`NUM_DIGITS` selects the size and its input files.

| Command | What it runs |
| --- | --- |
| `make pipeline NUM_DIGITS=240` | Estimates polynomial quality, forges a polynomial, samples its relations, estimates the filtered matrix size, and benchmarks Krylov on the node. |
| `make baseline_sizes NUM_DIGITS=240` | Scores the reference polynomial, samples its relations, and estimates matrix shape and density. |
| `make comparison NUM_DIGITS=240` | Runs the estimator and the reference-polynomial size workflow, then writes a side-by-side report. |

Add `N_CANDIDATES=5` to `pipeline` or `comparison` to run multiple forged
polynomials. Make reuses existing outputs. Add `-n` to preview the commands.

### Run individual steps

Use `make <target> NUM_DIGITS=240`. Make runs any missing prerequisites.

| Step | Estimator target | Baseline target |
| --- | --- | --- |
| Load and save the run configuration | `setup_pipeline` | `setup_baseline` |
| Run a reduced polynomial selection or score the reference polynomial | `reduced_polyselect` | `baseline_score` |
| Estimate lognorm and alpha | `estimation_lognorm`, `estimation_alpha` | |
| Forge a polynomial matching the estimates | `forging` | |
| Sample unique relations | `las_duplicate_removal` | `baseline_las_duplicate_removal` |
| Measure two-sided LAS timings | `las_2_sided` | `baseline_las_2_sided` |
| Filter fake relations to build a matrix | `filtering` | `baseline_filtering` |
| Benchmark Krylov on the node or record baseline matrix shape and density | `linalg` | `baseline_linalg` |

To regenerate reports from saved results, use `report`, `baseline_report`,
or `report_comparison`.
Under `PATH_WORKDIR`, reports are at `<size>/07_report/report.md`,
`<size>_baseline/report/report.md`, and `<size>_comparison/report.md`.
Step logs are in the `logs/` directory of each estimator or baseline run.

### Clean up

Use `make <target> NUM_DIGITS=240` to clean outputs in the estimator workdir
for that size.

- `clean_logs` removes log directories and keeps experiment results.
- `clean_polyselect`, `clean_forging`, `clean_las`, `clean_filtering`, and
  `clean_linalg` remove the selected step's outputs.
- `clean_all` combines those cleanup steps and removes the saved estimator
  configuration. Use a fresh `PATH_WORKDIR` for a fully independent rerun.

## Reproduce the benchmarks

### Small moduli

From the repository root after installation, run:

```bash
./reproducibility_scripts/full_runs_small_moduli.sh
# Try one size with fewer threads first:
./reproducibility_scripts/full_runs_small_moduli.sh --threads 4 105
```

The default run compares the estimator and reference polynomial at every
size from 105 to 165 digits in steps of five. The launcher caps the
configured thread counts to the available CPUs unless you pass `--threads`.
Each run creates a directory
under `reproducibility_results/` with its own `.env`, reports, logs, figures,
and `analysis.executed.ipynb`. The notebook cells for full baseline BWC
timings and split matrix blocks are disabled because the benchmark does
not produce those files yet.

To regenerate the notebook and its figures from a completed run, use
`./reproducibility_scripts/full_runs_small_moduli.sh --notebook-only <run-directory>`.

### Record comparisons

After installation, run the launcher for the record you want:

```bash
./reproducibility_scripts/record_240.sh
./reproducibility_scripts/record_250.sh
./reproducibility_scripts/record_260.sh
./reproducibility_scripts/record_270.sh
```

Each launcher runs the estimator and reference-polynomial comparison with
the bundled configs. It saves a dedicated `.env`, `benchmark.log`, and the
comparison report (`<size>_comparison/report.md`) in a new directory under
`reproducibility_results/`. These runs reproduce the sampled comparisons
with the published reference values. The supplied configs request 512 threads.

Add `--dry-run` to preview the commands or `--timings` to collect fresh
two-sided LAS timings after the comparison.

### Prospective studies

Run the target for the desired modulus size from the repository root with
`CADO_BUILD_DIR` and `PATH_WORKDIR` set in `.env`.

```bash
make prospective_960  # 960 bits, 289-digit workdir
make prospective      # 1024 bits, 308-digit workdir
```

Both targets use their bundled configs and rank forged polynomials by
highest Murphy E. They request 128 and 64 special-q samples per slice,
respectively, and project linear algebra cost from a full-node Krylov
benchmark. Add `N_CANDIDATES=5` to compare multiple forged polynomials.
The report is at `<PATH_WORKDIR>/<size>/07_report/report.md`. Use a fresh
`PATH_WORKDIR` for an independent run.
