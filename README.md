# RSA estimator

Run pipeline steps with `make <step> NUM_DIGITS=155`, using the paths configured
in `.env`. Make runs a step only when its output is missing or out of date.

## Step logging

Each execution of a pipeline or baseline step writes a separate plain-text log:

```text
<PATH_WORKDIR>/155/logs/01_reduced_polyselect_<UTC timestamp>_<unique id>.log
<PATH_WORKDIR>/155_baseline/logs/04_baseline_linalg_<UTC timestamp>_<unique id>.log
```

Logs include start and completion markers, elapsed time, progress, diagnostics,
and failure tracebacks. Setup uses the `00_` prefix. Pipeline step prefixes are
`01_reduced_polyselect`, `02_estimation_lognorm`, `03_estimation_alpha`,
`04_forging`, `05_las_forged_poly`, `07_filtering`, and `08_linalg`.
The `06_` prefix is reserved for `las_cado_poly`, whose runner is currently absent.
Baseline prefixes are `00_setup_baseline`, `01_baseline_score`,
`02_baseline_las`, `03_baseline_filtering`, and `04_baseline_linalg`.
Existing output directories are unchanged. Direct `uv run` commands and calls to
these runner functions use the same logging behavior; setup functions also log
when called directly. An up-to-date Make target produces no new log.

The console shows **INFO** and above; files retain **DEBUG** and above. INFO
reports progress and results, DEBUG holds detailed commands and candidate
activity, WARNING indicates recoverable problems or retries, and ERROR reports
failed operations. Level labels are colored on interactive terminals. Set
`NO_COLOR` (even to an empty value) to disable color. Files and socket records
remain plain text. Socket logging remains available at INFO on
`127.0.0.1:19996`.

Override verbosity through `.env` or environment variables:

```bash
RSA_ESTIMATOR_CONSOLE_LEVEL=DEBUG make forging NUM_DIGITS=155
RSA_ESTIMATOR_FILE_LEVEL=INFO uv run --env-file .env reduced_polyselect 155
NO_COLOR=1 make estimation_lognorm NUM_DIGITS=155
```

Supported levels are DEBUG, INFO, WARNING, ERROR, CRITICAL, and NOTSET.
Raw CADO stdout/stderr stay in their existing files for parsing. Step logs record
command identity, full command lines at DEBUG, return codes, timings, and raw
output paths. Logs are retained without automatic rotation or deletion. Cleanup
commands and benchmark-specific logging configuration are outside this policy.
