"""Replot the archived root optimization comparison or rerun it on saved inputs."""

import argparse
import json
import re
from math import isfinite
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

HERE = Path(__file__).resolve().parent


def plot_results(scores, yields, output_dir):
    fig, ax = plt.subplots()
    for column, label in (("ropt", "ropt"), ("our_work", "our work")):
        ax.scatter(scores.index, scores[column], label=label)
    ax.set(xlabel="Number of digits", ylabel="E-score")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "fig_ropt.png")
    plt.close(fig)
    plot_yields(yields, output_dir)


def plot_yields(yields, output_dir):
    fig, ax = plt.subplots()
    values = yields["I"].unique()
    colors = dict(zip(values, sns.color_palette("Set2", n_colors=len(values))))
    # The benchmark samples every five digits. Place transitions between samples.
    half_step = 2.5
    for _, band in yields.groupby(
        yields["I"].ne(yields["I"].shift()).cumsum(), sort=False
    ):
        value = band["I"].iloc[0]
        left, right = band.index[0] - half_step, band.index[-1] + half_step
        ax.axvspan(left, right, color=colors[value], alpha=0.25, zorder=0)
        ax.text(
            (left + right) / 2,
            1.02,
            f"I = {value:g}",
            transform=ax.get_xaxis_transform(),
            ha="center",
            va="bottom",
        )

    for column, label in (("ropt", "ropt"), ("our_work", "our work")):
        ax.plot(yields.index, yields[column], label=label)
    if "baseline" in yields:
        ax.plot(yields.index, yields["baseline"], label="Baseline polynomial")
    ax.set(
        xlabel="Number of digits",
        ylabel="Mean relations per special-q",
        xlim=(yields.index[0] - half_step, yields.index[-1] + half_step),
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "fig_ropt_las.png")
    plt.close(fig)


def add_baseline_yields(yields, path):
    baseline = pd.read_csv(path, usecols=["num_digits", "baseline"])
    baseline = baseline.set_index("num_digits")["baseline"]
    if not baseline.index.is_unique:
        raise ValueError(f"{path} contains duplicate digit sizes")
    missing = yields.index.difference(baseline.index)
    if len(missing):
        sizes = ", ".join(map(str, missing))
        raise ValueError(f"{path} is missing baseline yields for: {sizes}")
    baseline = pd.to_numeric(baseline.reindex(yields.index), errors="raise")
    if not baseline.map(lambda value: isfinite(value) and value >= 0).all():
        raise ValueError(f"{path} must contain finite, nonnegative baseline yields")
    return yields.assign(baseline=baseline)


def read_las_manifest(path):
    data = json.loads(path.read_text())
    if "avg_relations" not in data:
        raise ValueError(f"No avg_relations measurement in {path}")
    return data


def collect_saved_yields(run_dir, ropt_dir, max_digits=None):
    recorded_I = pd.read_csv(HERE / "ropt_las.csv", index_col=0)["I"]
    ropt_csv = ropt_dir / "ropt_las.csv"
    if ropt_csv.is_file():
        ropt = pd.read_csv(ropt_csv, index_col=0)
        if "ropt" not in ropt or not ropt.index.is_unique:
            raise ValueError(f"{ropt_csv} must have one ropt yield per digit size")
        if max_digits is not None:
            ropt = ropt.loc[ropt.index <= max_digits]
    else:
        sizes_file = run_dir / "sizes.manifest"
        sizes = (
            json.loads(sizes_file.read_text())["sizes"]
            if sizes_file.is_file()
            else recorded_I.index
        )
        rows = []
        for size in sizes:
            if max_digits is not None and size > max_digits:
                continue
            data = read_las_manifest(ropt_dir / str(size) / "04_las" / "las.manifest")
            rows.append((size, data["avg_relations"], data.get("I")))
        ropt = pd.DataFrame(rows, columns=["num_digits", "ropt", "I"]).set_index(
            "num_digits"
        )

    ropt = ropt.sort_index()
    if ropt.empty:
        raise ValueError(f"No ropt yields found in {ropt_dir}")
    yields = ropt[["ropt"]].copy()
    yields["I"] = recorded_I.reindex(yields.index)
    if "I" in ropt:
        yields["I"] = ropt["I"].fillna(yields["I"])
    if yields["I"].isna().any():
        raise ValueError("Missing I values for sizes outside the archived experiment")

    yields["our_work"] = [
        read_las_manifest(run_dir / str(size) / "04_las" / "las.manifest")[
            "avg_relations"
        ]
        for size in yields.index
    ]
    yields["baseline"] = [
        read_las_manifest(run_dir / f"{size}_baseline" / "las" / "las.manifest")[
            "avg_relations"
        ]
        for size in yields.index
    ]
    for column in ("ropt", "our_work", "baseline", "I"):
        yields[column] = pd.to_numeric(yields[column], errors="raise")
        if not yields[column].map(lambda value: isfinite(value) and value >= 0).all():
            raise ValueError(f"{column} must contain finite, nonnegative values")
    return yields[["ropt", "our_work", "baseline", "I"]]


def measure_record(config, output_dir):
    # Only rerunning the measurements requires the estimator and CADO-NFS.
    from rsa_estimator.cado.commands import las, makefb, polyselect_ropt
    from rsa_estimator.parsing.parse_polyselect import (
        PolynomialPolyselect,
        RecordPolyselect,
        load_csv_polyselect,
        reexport_logs,
    )
    from rsa_estimator.pipeline.las import parse_and_export_results_las
    from rsa_estimator.pipeline.manifest import Manifest

    polyselect = config.path_folder_polyselect
    degree = config.cado_configs.config_polyselect.degree
    df = load_csv_polyselect(polyselect / "polyselect.log.csv", degree=degree)
    with (polyselect / "polyselect.log").open() as log:
        for line in log:
            if match := re.match(r"n: (\d+)", line):
                modulus = int(match[1])
                break
        else:
            raise ValueError(f"No modulus found in {polyselect / 'polyselect.log'}")

    # Preserve the original experiment's ascending exp_E selection.
    index = df["opt_exp_E"].idxmin()
    row = df.loc[index]
    poly = PolynomialPolyselect(
        "opt",
        n=modulus,
        Y0=row["opt_Y0"],
        Y1=row["opt_Y1"],
        coeffs={power: row[f"opt_c{power}"] for power in range(degree + 1)},
        exp_E=row["opt_exp_E"],
        lognorm=row["opt_lognorm"],
        skew=row["opt_skew"],
        rroots=row["opt_rroots"],
    )
    filtered_poly = output_dir / "filtered_polys.log"
    reexport_logs({index: RecordPolyselect(index, None, poly)}, filtered_poly)

    ropt_config = config.cado_configs.config_ropt
    ropt_config.t = config.n_threads
    ropt_config.inputpolys = filtered_poly
    ropt_log = output_dir / "filtered_polys_ropt.log"
    polyselect_ropt(ropt_config.compile_cmd(), stdout=ropt_log)
    average = re.search(
        r"# Average exp_E: [^,]+, average E: (\S+)", ropt_log.read_text()
    )
    if average is None:
        raise ValueError(f"No average E-score found in {ropt_log}")

    lognorm = Manifest.load("estimation_lognorm", config.path_estimation_lognorm).dict
    alpha = Manifest.load("estimation_alpha", config.path_estimation_alpha).dict
    estimated_score = lognorm["estimation_lognorm"] + alpha["estimation_alpha"]

    # Keep the original LAS input (the exported size-optimized polynomial).
    las_config = config.cado_configs.config_las
    factor_base = output_dir / "factor_base.fb1.gz"
    makefb(las_config.compile_command_makefb(filtered_poly, factor_base))
    q0 = int(las_config.qmin)
    q1 = 2 * q0
    relations = output_dir / "ropt_relations.las"
    las(
        las_config.compile_command_las(
            filtered_poly, factor_base, relations, q0, q1, n_sample=100, t=180
        )
    )
    data = parse_and_export_results_las(f"{relations}_{q0}_{q1}")
    return float(average[1]), estimated_score, data["avg_relations"], las_config.I


def rerun(sizes, workdir, comparison_workdir, output_dir):
    from rsa_estimator.pipeline.config_pipeline import load_config_for_runners
    from rsa_estimator.pipeline.manifest import Manifest

    scores, yields = [], []
    for size in sizes:
        config = load_config_for_runners(size, path_workdir_root=workdir)
        comparison = load_config_for_runners(size, path_workdir_root=comparison_workdir)
        previous_yield = Manifest.load("las", comparison.path_manifest_las).dict[
            "avg_relations"
        ]
        run_dir = output_dir / str(size)
        run_dir.mkdir()
        ropt_score, estimated_score, measured_yield, sieve_I = measure_record(
            config, run_dir
        )
        scores.append((ropt_score, estimated_score))
        yields.append((measured_yield, previous_yield, sieve_I))

    scores = pd.DataFrame(scores, index=sizes, columns=["ropt", "our_work"])
    yields = pd.DataFrame(yields, index=sizes, columns=["ropt", "our_work", "I"])
    scores.to_csv(output_dir / "ropt.csv")
    yields.to_csv(output_dir / "ropt_las.csv")
    return scores, yields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workdir", type=Path, help="Saved polynomial selection and estimation runs"
    )
    parser.add_argument(
        "--comparison-workdir", type=Path, help="Saved comparison LAS manifests"
    )
    parser.add_argument("--output-dir", type=Path, help="Directory for generated files")
    parser.add_argument(
        "--run-dir",
        type=Path,
        help="Run containing saved estimator and baseline yields",
    )
    parser.add_argument("--ropt-dir", type=Path, help="Directory with saved ropt yields")
    parser.add_argument(
        "--max-digits", type=int, help="Largest digit size to include from saved runs"
    )
    parser.add_argument(
        "--baseline-yields",
        type=Path,
        help="CSV containing num_digits and baseline (mean relations per special-q)",
    )
    args = parser.parse_args()
    if args.max_digits is not None and args.max_digits < 1:
        parser.error("--max-digits must be positive")
    if args.run_dir is not None or args.ropt_dir is not None:
        if args.run_dir is None or args.ropt_dir is None or args.output_dir is None:
            parser.error(
                "--run-dir, --ropt-dir, and --output-dir must be supplied together"
            )
        if any(
            value is not None
            for value in (args.workdir, args.comparison_workdir, args.baseline_yields)
        ):
            parser.error(
                "--run-dir and --ropt-dir are a separate mode for saved yields"
            )
        output_dir = args.output_dir.resolve()
        if output_dir in (args.run_dir.resolve(), args.ropt_dir.resolve()):
            parser.error("--output-dir must be separate from the input directories")
        try:
            yields = collect_saved_yields(args.run_dir, args.ropt_dir, args.max_digits)
        except (OSError, ValueError, KeyError) as error:
            parser.error(str(error))
        output_dir.mkdir(parents=True, exist_ok=True)
        yields.to_csv(output_dir / "ropt_las.csv", index_label="num_digits")
        plot_yields(yields, output_dir)
        return

    if args.max_digits is not None:
        parser.error("--max-digits requires --run-dir and --ropt-dir")
    if (args.workdir is None) != (args.comparison_workdir is None):
        parser.error("--workdir and --comparison-workdir must be supplied together")
    if args.workdir is not None and args.output_dir is None:
        parser.error("rerunning requires a new --output-dir")

    scores = pd.read_csv(HERE / "ropt.csv", index_col=0)
    yields = pd.read_csv(HERE / "ropt_las.csv", index_col=0)
    output_dir = (args.output_dir or HERE).resolve()
    if args.workdir is not None:
        if output_dir.exists():
            parser.error("choose a new --output-dir for rerunning")
        output_dir.mkdir(parents=True)
        scores, yields = rerun(
            scores.index, args.workdir, args.comparison_workdir, output_dir
        )
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
    baseline_path = args.baseline_yields or HERE / "baseline_yields.csv"
    if args.baseline_yields is not None or baseline_path.is_file():
        try:
            yields = add_baseline_yields(yields, baseline_path)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    plot_results(scores, yields, output_dir)


if __name__ == "__main__":
    main()
