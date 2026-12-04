# Root optimization comparison

This folder contains the script, saved measurements, and figures for the
105–165 digit experiment. It can be shared separately from the estimator.

To redraw both figures from the saved CSVs, use Python with Matplotlib,
pandas, and seaborn installed:

```bash
python experiment.py --output-dir figures
```

To regenerate the yield comparison from two saved runs:

```bash
python experiment.py --run-dir /path/to/small-moduli-run \
    --ropt-dir /path/to/ropt-results --max-digits 155 --output-dir comparison
```

`--run-dir` provides the estimator's `<size>/04_las/las.manifest` and the
baseline's `<size>_baseline/las/las.manifest`. `--ropt-dir` provides either
`ropt_las.csv` or per-size `<size>/04_las/las.manifest` files. The script
writes `ropt_las.csv` and `fig_ropt_las.png` under `--output-dir` without
rerunning CADO-NFS. If the ropt results lack `I`, the plot uses the
archived setting for each size.
Omit `--max-digits` to include every saved size.
Missing measurements stay blank in the CSV. The curves connect the available points.
Sizes with no measurements are omitted.

To add the baseline polynomial to the yield figure, supply a CSV with
`num_digits,baseline` columns and mean relations per special-q for the
sizes you measured:

```bash
python experiment.py --baseline-yields /path/to/baseline_yields.csv --output-dir figures
```

The script also uses a `baseline_yields.csv` placed beside it automatically.

The `I` values in `ropt_las.csv` are from the corresponding bundled CADO
parameter files. The yield series retain the labels from the original CSV.
The measurement script passed the exported size-optimized polynomial to LAS.
The `ropt` yield label therefore does not establish that LAS used a
root-optimized polynomial.

To rerun the measurements, use an environment with the estimator installed
and the compiled CADO-NFS binaries available via `CADO_BUILD_DIR`:

```bash
python experiment.py --workdir /path/to/estimator-run \
    --comparison-workdir /path/to/comparison-run --output-dir rerun
```

The first work directory must contain the saved configs, polyselect logs
and CSVs, and lognorm and alpha estimates for every size in the CSV. The
second must contain the corresponding configs and LAS manifests. The script
writes its new logs, CSVs, and plots under the new output directory.
