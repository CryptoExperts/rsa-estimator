# RSA estimator

Run pipeline steps with `make <step> NUM_DIGITS=155`, using the paths configured
in `.env`. Make runs a step only when its output is missing or out of date.

Set `PATH_CONFIGS` to the folder containing pipeline configs named
`<NUM_DIGITS>.json5`. For example, the Docker environment uses
`PATH_CONFIGS=/home/estimator/rsa_estimator/src/benches/records/configs`, so
`NUM_DIGITS=250` selects `configs/250.json5`. This replaces the former
`PATH_CONFIG_PIPELINE` file setting. Baseline setup uses
`PATH_CONFIGS_BASELINE/<NUM_DIGITS>.json5`, replacing `PATH_CONFIG_BASELINE`.
The Docker baseline directory is `src/benches/records/baseline_configs` under
the container's project root. Other benchmark configs must likewise
be placed in the selected directory under their digit count.

Setup saves the selected configuration in `<PATH_WORKDIR>/<NUM_DIGITS>/config.pickle`;
subsequent steps load that saved configuration.

Saved results can be reported from a different workdir location, including an
SSHFS mount of Grid'5000 results. Point `PATH_WORKDIR` in your local `.env` to
the mounted directory, then run:

```bash
uv run --env-file .env report 240
uv run --env-file .env compute_las_timings 240 --workflow comparison
```

Loading automatically translates paths under the original workdir to the local
mount, including baseline paths, saved candidate locations, shared preparation
inputs, and report/log paths. Both current and older nested candidate layouts
are supported. The mapping happens in memory: saved `config.pickle` files and
`candidate_comparison.json` are not rewritten. Setup does not need to be rerun.
CADO installation and other paths outside the original workdir are unchanged.

## Step logging

Use `make clean_logs NUM_DIGITS=240` (or `uv run --env-file .env clean-logs 240`)
to remove the `logs`, `logs_cado_stdout`, and `logs_cado_stderr` directories
throughout that size's workdir, including candidate and one-sided run logs.
It works even without a saved config and keeps experimental results. Python
step durations read from those logs will no longer be available when reports
are regenerated. `make clean_all NUM_DIGITS=240` also removes these logs.

Each execution of a pipeline or baseline step writes a separate plain-text log:

```text
<PATH_WORKDIR>/155/logs/01_reduced_polyselect_<UTC timestamp>_<unique id>.log
<PATH_WORKDIR>/155_baseline/logs/06_baseline_linalg_<UTC timestamp>_<unique id>.log
```

Logs include start and completion markers, elapsed time, progress, diagnostics,
and failure tracebacks. Setup uses the `00_` prefix. Pipeline step prefixes are
`01_reduced_polyselect`, `02_estimation_lognorm`, `03_estimation_alpha`,
`04_forging`, `05_las_duplicate_removal`, `06_las_two_sided`,
`07_las_one_sided`, `08_filtering`, and `09_linalg`.
Baseline prefixes are `00_setup_baseline`, `01_baseline_score`,
`02_baseline_las_duplicate_removal`, `03_baseline_las_two_sided`,
`04_baseline_las_one_sided`, `05_baseline_filtering`, and `06_baseline_linalg`.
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

## One-sided sieving benchmark

`make las_duplicate_removal NUM_DIGITS=155` measures unique relations with
CADO duplicate removal. `make las_2_sided NUM_DIGITS=155` runs only the small-q
and large-q two-sided timing work. `make las_1_sided NUM_DIGITS=155` runs only
the one-sided benchmark. The timing benchmarks use the large-q interval only
when `0 < bound_large_sq < config_las.qmax`. Filtering depends on the duplicate-removal step.

`make estimations NUM_DIGITS=155` runs the complete non-baseline workflow:
setup, polynomial selection and estimations, forging, duplicate removal,
two-sided and one-sided LAS, filtering, and linear algebra.

Configure `tasks.sieve.onesided.*` entries in your CADO parameter file
(`PATH_CADO_PARAMETERS/params.c<NUM_DIGITS>`). This section inherits ordinary LAS
settings, with isolated overrides, and always sets `lim0=0`. Define
`batchlpb0`, `batchlpb1`, `batchmfb0`, and `batchmfb1`; no values from the example
Bash benchmark are supplied automatically. For example, set
`tasks.sieve.onesided.batchlpb0 = <your chosen bound>` using a numeric value.
You may also override LAS settings such as `mfb0`, `lpb0/1`, `lim1`, `A` or `I`,
`lambda0/1`, `bkmult`, `bkthresh1/2`, and `seed`. Batch chunk size is configurable
through `tasks.sieve.onesided.batch-print-survivors-filesize`.
`tasks.sieve.onesided.ncurves` is passed to finishbatch when specified; support
for overriding ECM effort depends on the CADO build (the bundled finishbatch
source currently hardcodes 50 curves despite declaring that option).

Rerun pipeline setup after changing the parameter file so the serialized config
contains the new settings. Then run the LAS step directly if Make considers its
manifest up to date:

```bash
uv run --env-file .env setup 155
make las_duplicate_removal NUM_DIGITS=155
make las_2_sided NUM_DIGITS=155
make las_1_sided NUM_DIGITS=155
```

The pipeline config accepts `nb_finishbatch` (default 6) and
`finishbatch_threads` (default 8). LAS uses `auto` and the configured
`memory_margin` (default 55). These processes overlap, so the worker settings
should fit the machine on which you benchmark.

Artifacts live under `04_las/one_sided/`: `cache/<identity>/` contains batch
products, a compatible factor base, warm-up logs, and the LAS cache;
`run_<q0>_<q1>_<id>/` contains LAS stdout/stderr, final relations under `rels/`,
and individual finishbatch stderr files under `logs/`. The cache identity
includes polynomial content, effective parameters, and executable identities.
Completed survivor files are processed once, while `.part` files are ignored
until renamed by LAS. Successful survivor inputs are removed. Failures and
interruptions stop outstanding processes, retain diagnostics, and leave
previous manifest results intact.

`las.manifest` gains `timings_rusage_one_sided` (`cpu_time`, `wct_time`) and
`relations_one_sided` (`total_relations`, `n_special_q`, `avg_relations`,
`relations_details`). Counts refer to final finishbatch relations, without
removing duplicates. Per-task counts include completed special-q tasks yielding
zero relations and distinguish multiple roots of the same prime. Discarded LAS
tasks are excluded, matching the existing relation-count benchmark; malformed
or ambiguous task attribution raises an error rather than returning biased
averages.

Timing covers measured LAS launch through the final finishbatch completion;
precomputation, factor-base creation, and warm-up are excluded. CPU time is the
single aggregate child-usage difference over that interval, so concurrent
workers are not double-counted. This assumes no unrelated child processes are
reaped by the same Python process during measurement. `one_sided_metadata`
records the effective parameters, resource settings, q range, cache identity,
run directory, LAS wall time, and individual batch job wall times.

## Baseline comparisons

`make baseline NUM_DIGITS=250` runs reference-polynomial scoring, duplicate
removal, two-sided and one-sided LAS benchmarks, fake-relation filtering,
and full BWC linear algebra.
The LAS implementations and manifest fields are shared with the pipeline;
results and logs live under `<PATH_WORKDIR>/<NUM_DIGITS>_baseline`.
Individual targets are `baseline_score`, `baseline_las_duplicate_removal`,
`baseline_las_2_sided`, `baseline_las_1_sided`, `baseline_filtering`, and
`baseline_linalg`.

Baseline filtering uses the same fake_rels → purge → merge → replay workflow
as the pipeline, with the reference polynomial, baseline settings, and baseline
duplicate-removal samples. Linear algebra reads the resulting baseline matrix
shape and density, scales by the baseline shrink factor, generates a full random
matrix, and runs BWC. No pipeline run is required. Filtering completion is stamped
only after replay succeeds; the linalg manifest is written after BWC succeeds.
One-sided baseline runs require the same `tasks.sieve.onesided.*` parameters as
pipeline runs. After upgrading an existing workdir, rerun `make setup_baseline
NUM_DIGITS=250 -B` to refresh the saved configuration with the filtering paths.

## Grid’5000 submission

Use `docker/api.py` to choose the digit count, workflow, mode, and cluster:

```bash
python3 docker/api.py 250 --workflow baseline --mode timings --cluster grdix --dry-run
python3 docker/api.py 250 --workflow baseline --mode timings --cluster grdix
```

`--dry-run` prints the payload without prompting for a password or submitting.
Submission uses a hidden password prompt. `--username` defaults to `nbon`;
`--directory` defaults to `/home/<username>/rsa_estimator` on the remote machine.
The site remains Nancy. Job stdout/stderr files are written directly in that
remote directory, with digit count, workflow, mode, cluster, and job ID in their
names.

Only `run_grid5k.sh` needs to be deployed alongside the Docker image archive:

```bash
bash run_grid5k.sh 250 baseline timings
```

| Workflow | Mode | Make targets inside Docker |
|---|---|---|
| `estimation` | `sizes` | `pipeline` (duplicate removal → filtering → linalg → report) |
| `estimation` | `timings` | `timings` (all saved candidates, then regenerate reports) |
| `baseline` | `sizes` | `baseline_sizes` (scoring, duplicate removal → filtering → BWC → report) |
| `baseline` | `timings` | `baseline_timings` (saved reference polynomial, then regenerate reports) |
| `comparison` | `sizes` | `comparison` (estimation + baseline + all reports) |
| `comparison` | `timings` | `comparison_timings` (available estimation + baseline benchmarks, then all reports) |

Mode `sizes` excludes the two-sided and one-sided timing benchmarks.
Sizes mode builds missing prerequisites. Timings mode requires saved configurations
and polynomials and never runs setup, forging, duplicate removal, filtering, or linalg.
The cluster is chosen
by the scheduler; the launcher does not need it. `NAME_IMAGE` and
`WORKDIR_GRID5K` remain configurable through the launcher's environment.

Generate reports with `make report NUM_DIGITS=250` or
`make baseline_report NUM_DIGITS=250`. These commands report saved results without
running computations; missing manifests or fields display `-`.
The baseline report is written to `<PATH_WORKDIR>/250_baseline/report/report.md`
and includes reference-polynomial statistics, relation estimates, matrix
properties, full BWC CPU/wall-clock timings, and Python step timings.
It uses only baseline results. The direct command
`uv run --env-file .env report_baseline 250` reports existing results without
running computation steps.

`make pipeline`, `make estimations`, and `make baseline` generate their report
after all requested computations finish. Grid’5000 mode `sizes` also finishes
with a report for either workflow, without running LAS timing benchmarks.

Compare both workflows for the same digit count with:

```bash
make report_comparison NUM_DIGITS=250
```

This first runs `make report` and `make baseline_report` using saved results,
then writes `<PATH_WORKDIR>/250_comparison/report.md`. Missing results remain `-`;
no computation is triggered. It includes
side-by-side results and Python step timings, followed by both detailed reports.
Pipeline block-benchmark and baseline full-BWC timings are labeled as different
workloads. To aggregate existing manifests and logs without running prerequisites,
use `uv run --env-file .env report_comparison 250`.

Reports automatically include published reference values when
`src/benches/records/theory_data/<NUM_DIGITS>.json` is available. Pipeline and
baseline reports add a published-results comparison; the combined report adds
a Published column. Missing files omit these additions, and missing individual
metrics display `-`. Supplied values, including rounded E-scores, are preserved.
Set `PATH_THEORY_DATA` to use another directory with the same filename convention.

Published two-sided LAS benchmarks use these optional fields in the same JSON file:

| Field | Value to supply |
| --- | --- |
| `2-sided_core-sec-per-sq` | Published core-seconds per special-q |
| `2-sided_estimated-interval-core-years` | Published estimated core-years for the complete two-sided interval |

The 240-digit file provides placeholders (`null`). Reports accept both values
without requiring sample measurements or q bounds. Two-sided totals are shown in
both CPU seconds and core-years, using 365.25 days per core-year. The published
total is entered in core-years and converted to seconds for the seconds row.
These appear in the
Published column of the LAS benchmark tables, including all-candidate comparisons.
Missing fields remain dashes; no one-sided or complete-range total is inferred
from a two-sided benchmark alone. CPU seconds are used as supplied, without
normalizing for SMT or converting physical-core time.

### Comparing forged candidates

```bash
make pipeline NUM_DIGITS=250 N_CANDIDATES=5
# Alternatively, rank by largest Murphy E:
make pipeline NUM_DIGITS=250 N_CANDIDATES=5 CANDIDATE_RANKING=highest
```

The default ranking, `reference`, selects candidates whose Murphy E is closest
to that of the reference polynomial, matching the existing selection rule.
Selection and estimation run once. Each selected candidate then runs duplicate
removal, fake-relation filtering, and the linalg block benchmark sequentially.
LAS timing benchmarks are not included. Asking for more candidates than forging
produced fails explicitly; increase the forging generation settings if needed.

Candidate outputs and logs are isolated under
`<PATH_WORKDIR>/<NUM_DIGITS>/run_candidates/`. Successful runs can be reused;
changed saved settings or candidate contents select a different directory.
The report at `<PATH_WORKDIR>/<NUM_DIGITS>/07_report/report.md` compares the
candidates and includes their detailed results, timings, and optional published
values. Shared preparation timings are listed separately.

After a multi-candidate run, `make report_comparison NUM_DIGITS=250` automatically
uses **all candidates in the saved selection**, regardless of the default
`N_CANDIDATES=1`. It regenerates both individual reports, then writes an overview
table with every candidate, the baseline, and optional published results, followed
by detailed comparisons. It does not rerun the single-polynomial pipeline when
that saved selection exists. Missing baseline results remain `-`.

Use `make comparison NUM_DIGITS=250 N_CANDIDATES=5` to run estimation and baseline
before reporting, explicitly selecting/running five candidates.
With no saved candidate selection, the default retains the single-polynomial
workflow. Direct `uv run --env-file .env report 250` and `report_comparison 250`
regenerate the most recently saved selection without running computations.

Grid’5000 supports the same candidate options:

```bash
python3 docker/api.py 250 --workflow estimation --mode sizes --cluster grdix \
  --n-candidates 5 --candidate-ranking highest --dry-run
# Remove --dry-run to submit.
```

The API invokes `bash run_grid5k.sh 250 estimation sizes 5 highest`. The last
two launcher arguments are optional (defaults: `1 reference`), preserving existing
three-argument calls. Both options are passed as Make command-line variables
inside Docker. Selecting multiple candidates requires workflow `estimation` or
`comparison` and mode `sizes`; timings mode automatically uses every candidate
in the saved selection, without candidate-count or ranking options. Ranking `reference`
selects candidates closest to the reference Murphy E. Deploy the updated launcher
and an image containing the multi-candidate implementation before submitting.

### Prospective RSA-1024 study

```bash
make prospective
make prospective N_CANDIDATES=5
```

These run the estimation pipeline through its report, using the 308-digit workdir
and `src/benches/prospective/RSA_1024/configs/308.json5`. The explicit
`modulus_bits=1024` generates an exactly 1024-bit sample modulus. The supplied
experimental c310 parameters are retained numerically and renamed `params.c308`;
they have not been retuned or validated as published results.

`load_reference_polynomial=false` skips reference-polynomial loading. Forging and
candidate selection use highest Murphy E. No baseline, reference polynomial, or
published data is required. `PATH_WORKDIR` and `CADO_BUILD_DIR` still come from your
usual environment or `.env`; the prospective target selects its own config and
parameter directories. The old `uv run --env-file .env prospective` entry point
now delegates to this Make workflow.

Grid’5000 uses the same route automatically for 308 digits:

```bash
python3 docker/api.py 308 --workflow estimation --mode sizes --cluster grdix \
  --n-candidates 5 --dry-run
```

Remove `--dry-run` to submit. Ranking defaults to `highest` for this study.
Baseline and timings modes are unavailable for 308: there is no reference
polynomial and the supplied parameters do not define the one-sided batch settings.
Deploy the updated launcher and rebuild the image with the prospective files.


To submit estimation, baseline, and the comparison report as one Grid’5000 job:

```bash
python3 docker/api.py 250 --workflow comparison --mode sizes --cluster grdix \
  --n-candidates 5 --candidate-ranking highest
```

Omit the candidate options for the default run, or add `--dry-run` to preview the
submission. The launcher runs `make comparison` inside Docker, building
missing estimation and baseline results before generating all reports. The
comparison includes all saved candidates and optional published results. Workflow
Mode `sizes` requires baseline configuration. Mode `timings` benchmarks whichever
saved estimation and baseline configurations are available; it does not create
missing experiments. Comparison is unavailable for the prospective 308-digit study. Deploy the updated
`run_grid5k.sh` before using this workflow.

### Timing benchmarks on existing results

```bash
make timings NUM_DIGITS=250             # estimation: one polynomial or all saved candidates
make baseline_timings NUM_DIGITS=250    # reference polynomial
make comparison_timings NUM_DIGITS=250  # both workflows where available

uv run --env-file .env python -m rsa_estimator.timings 250 --only one-sided

python3 docker/api.py 250 --workflow comparison --mode timings --cluster grdix
```

Each invocation reruns the two-sided and enabled one-sided LAS benchmarks using
the saved configuration. With `--only one-sided` (or `--only two-sided`), only
that benchmark is rerun, preserving the other's measurements, status, and stamp.
This option also works with `--workflow baseline` or `--workflow comparison`.
A saved `candidate_comparison.json` determines which
candidates are benchmarked; no new ranking or selection takes place. A missing
polynomial or failed benchmark is recorded, and processing continues with the
remaining benchmarks and candidates. Timing status is saved in `timings_status.json`
and `las.manifest`, separately from the candidate's size-run status. Previous
measurements for a failed benchmark are cleared so they cannot appear as current
results. One-sided LAS is skipped when no large-q interval is configured.

Existing size results are preserved. Individual candidate, aggregate estimation,
and baseline reports are regenerated where configurations exist. When both
workflows exist, the baseline comparison report is regenerated too.

The **LAS timing benchmarks** table compares measured sample CPU/wall seconds,
actual special-q sample counts, CPU seconds per special-q, and estimated
full-interval CPU seconds. The
estimate uses the same prime-count approximation as unique-relation estimation;
it is not an elapsed-time prediction. Older measurements without interval metadata
retain their measured times and show a dash for the interval estimate. Python
step durations remain in the separate **Estimator timings** section.

To compute estimates from existing measurements without rerunning LAS:

```bash
uv run --env-file .env compute_las_timings 240
# Include the available baseline results too:
uv run --env-file .env compute_las_timings 240 --workflow comparison
```

The command processes every saved candidate, or the top-level polynomial for a
single-candidate run. It saves `timing_estimates` in each LAS manifest and
regenerates all available reports. Either benchmark may be missing; unavailable
values remain dashes. Older manifests use the saved configuration for missing
q-range metadata, while recorded benchmark bounds take precedence.

CPU seconds per special-q equal sample CPU seconds divided by the actual number
of sieved special-q values. The full-interval estimate uses
`estimate_total_time_las` to multiply this rate by the prime-count approximation
for that interval. A combined complete-range total is shown only when the
available benchmark intervals cover the entire configured q range.

These estimates are computed automatically after timing-mode benchmarks and
before reporting from `make estimations` or `make baseline`. You can also run
`make compute_las_timings NUM_DIGITS=240` independently; it has no benchmark
prerequisites, so it works with partially available measurements.

### One winner per root path

Forging evaluates up to `n_max_candidates_per_path` polynomial pairs for each
productive root path and saves only the pair with the **highest Murphy E**.
`n_paths` limits the number of productive paths, so at most `n_paths` candidates
are saved. A path can yield fewer pairs when its search is exhausted.

Each winner is stored in `03_forging/candidates/<id>/forged.poly`, with a
`path.json` recording the primes, root counts, attained alpha, number of evaluated
pairs, and winning pair's score/index. Ties keep the first candidate encountered.
The high-level selection ranks these path winners using its existing rule:
closest Murphy E to the reference when present, highest Murphy E otherwise.
The `n_candidates` forging-manifest field now counts saved path winners.
Multi-candidate reports retain the winners' path metadata.

To benchmark five winners, configure `n_paths` to at least five before running
`make pipeline N_CANDIDATES=5 NUM_DIGITS=250`. Raising `N_CANDIDATES` alone does
not increase the number of paths generated during forging. Existing saved
results are unchanged until forging is rerun.

During a multi-candidate run, errors in LAS, fake-relation generation, purge,
merge, replay, or linalg are recorded for that candidate, and processing continues
with the next selected candidate. Later stages of the failed candidate are
skipped. This includes command failures, parsing errors, and nonzero Python exit
codes. Ctrl+C still stops the batch.

Every selected candidate gets a standalone report immediately after it completes
or fails, including candidates reused from an earlier successful run:

```text
<PATH_WORKDIR>/<NUM_DIGITS>/run_candidates/<candidate>/
    status.json
    failure_traceback.log                 # on failure
    07_report/report.md
```

The report contains its status, available results, optional published comparisons,
completed-stage timings, and failure details with log locations. The aggregate
candidate and baseline-comparison reports retain every candidate, with unavailable
results shown as `N/A`. On linalg failure, available matrix estimates are retained
but failed benchmark timings are omitted. Retries clear old generated manifests
to avoid presenting stale results as current.

Failed runs have no completion marker and are retried on the next run; completed
candidates are reused. The selection still contains the requested number of
candidates, so failed candidates are not replaced by lower-ranked candidates.
A single-polynomial pipeline or baseline still stops normally on an error.


### Candidate directory layout

With `N_CANDIDATES=1`, the existing layout is unchanged. For multiple candidates:

```text
<PATH_WORKDIR>/<NUM_DIGITS>/
    config.pickle
    01_polyselect/                     # shared
    02_estimations/                    # shared
    03_forging/                        # shared generation and path winners
    logs/                              # shared preparation and aggregate report logs
    run_candidates/
        candidate_<id>_<fingerprint>/
            config.pickle              # references the shared preparation inputs
            forged.poly
            candidate.manifest         # this candidate's statistics and path
            04_las/
            05_filtering/
            06_linalg/
            07_report/report.md        # standalone candidate report
            logs/
            logs_cado_stdout/
            logs_cado_stderr/
            status.json
            completed.json             # successful candidates only
    07_report/report.md                # comparison of all selected candidates
    candidate_comparison.json
```

There is no nested digit-count directory in a candidate folder and no copies of
polyselect, estimation, or shared forging directories. Saved selections using
the old layout remain readable. When a completed old candidate is reused, its
outputs are moved into the new layout without recomputation; its old preparation
files are retained. The baseline layout and the final baseline-comparison report
at `<PATH_WORKDIR>/<NUM_DIGITS>_comparison/report.md` are unchanged.


Report generation tolerates absent, null, or incomplete manifest data. Available
values are retained, including zero; only missing cells show `-`. Derived E-scores
are computed only when both lognorm and alpha are available, while an explicitly
stored E-score can be reported independently. Missing matrix dimensions and BWC
timings are handled independently. Interrupted/unreadable manifest files are
reported as unavailable, with a log warning.

`make report`, `make baseline_report`, and `make report_comparison` read existing
results using their saved configurations and never rebuild missing experiments.
To compute missing results as well, use `make pipeline`, `make baseline_sizes`,
or `make comparison NUM_DIGITS=250 N_CANDIDATES=5`. Grid’5000 workflows still use
these computation targets before reporting.
