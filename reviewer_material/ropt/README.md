# Root optimization comparison

This folder contains the script, saved measurements, and figures for the
105–165 digit experiment. It can be shared separately from the estimator.

To redraw both figures from the saved CSVs, use Python with Matplotlib,
pandas, and seaborn installed:

```bash
python experiment.py --output-dir figures
```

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
