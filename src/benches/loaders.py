import json
import re

import galois
import pandas as pd
from numpy import inf

from baseline.config_baseline import ConfigBaseline
from rsa_estimator.cado.commands import mf_scan2
from rsa_estimator.cado.parameters import parse_polyselect_params_from_path
from rsa_estimator.parsing.parse_bwc import parse_log_bwc
from rsa_estimator.parsing.parse_matrix import compute_shape_and_density
from rsa_estimator.parsing.parse_polyselect import (
    load_csv_polyselect,
)
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline
from rsa_estimator.pipeline.forging import smallest_factor_resultant
from rsa_estimator.pipeline.manifest import Manifest
from rsa_estimator.polynomial import import_from_cado_file


def load_sizes(path):
    with open(path, "r") as f:
        return json.load(f)["sizes"]


###########PIPELINE#########
#### 01_polyselect ###


def load_data_polyselect(config):
    """Returns both the csv and the timings"""
    return load_csv_polyselect(
        config.path_polyselect_csv, config.cado_configs.config_polyselect.degree
    ), Manifest.load("polyselect", config.path_manifest_polyselect)


def load_all_data_polyselect(sizes, path):
    csvs, manifests = [], []
    for size in sizes:
        path_digit = path / f"{size}"
        config = ConfigPipeline.unserialize(path_digit)
        csv, manifest = load_data_polyselect(config)
        csvs.append(csv)
        manifests.append(manifest)
    df = pd.concat(csvs, keys=sizes, names=["num_digits"])
    timings = {
        "time_total_cpu": [manifest.dict["time total cpu"] for manifest in manifests],
        "time_sopt": [manifest.dict["time sopt"]],
    }
    df_timings = pd.DataFrame(timings, index=pd.Index(sizes, name="num_digits"))
    return df, df_timings


### 02_estimations ###


def load_estimations(config):
    """Returns both estimations"""
    with open(config.path_estimation_lognorm, "r") as f:
        estimations = json.load(f)
    with open(config.path_estimation_alpha, "r") as f:
        estimations.update(json.load(f))
    return estimations


def load_all_estimations(sizes, path):
    data = {"estimation_lognorm": [], "estimation_alpha": [], "estimation_E-score": []}
    for size in sizes:
        path_digit = path / f"{size}"
        config = ConfigPipeline.unserialize(path_digit)
        estimations_digits = load_estimations(config)
        data["estimation_lognorm"].append(estimations_digits["estimation_lognorm"])
        data["estimation_alpha"].append(estimations_digits["estimation_alpha"])
        data["estimation_E-score"].append(
            estimations_digits["estimation_lognorm"]
            + estimations_digits["estimation_alpha"]
        )
    return pd.DataFrame(data, index=pd.Index(sizes, name="num_digits"))


### 03_forging
"""Returns a df containing all the data on candidates, and the characteristics of the forged polynimoal"""


def parse_signs_candidate(file):
    SIGNS_RE = re.compile(r"^# signs: \((?P<signs>-?1(?:,\s*-?1)+)\),$")

    with open(file) as f:
        for line in f:
            if m := SIGNS_RE.match(line.strip()):
                signs = tuple(map(int, m.group("signs").split(",")))
                return signs
    raise ValueError("Failed to parse the signs in this candidate file")


def load_data_candidates(config):
    # retrieves the number of candidates
    n_candidates = Manifest.load("forging", config.path_manifest_forging).dict[
        "n_candidates"
    ]

    polynomial_files = [
        config.path_folder_candidates / f"{i}" / "forged.poly"
        for i in range(n_candidates)
    ]
    polynomials = [import_from_cado_file(file) for file in polynomial_files]
    signs = [parse_signs_candidate(file) for file in polynomial_files]
    for p in polynomials:
        p.compute_score()

    data_polynomials = []
    for i in range(n_candidates):
        data_polynomials.append(
            [
                polynomials[i].stats.lognorm,
                polynomials[i].stats.alpha,
                polynomials[i].stats.E,
                polynomials[i].stats.MurphyE,
                polynomials[i].compute_resultant(),
                signs[i],
                polynomials[i].g[0],
                polynomials[i].g[1],
            ]
        )

    df = pd.DataFrame.from_records(
        data_polynomials,
        columns=[
            "candidate_lognorm",
            "candidate_alpha",
            "candidate_E-score",
            "candidate_MurphyE",
            "resultant",
            "signs",
            "Y0",
            "Y1",
        ],
    )

    df["divisor_resultant"] = [
        smallest_factor_resultant(file) for file in polynomial_files
    ]

    forged_poly = import_from_cado_file(config.path_forged_poly)
    forged_poly.compute_score()

    divisor_resultant_forged_poly = galois.trial_division(
        abs(forged_poly.compute_resultant()), B=1000
    )[0]
    if not divisor_resultant_forged_poly:
        divisor_resultant_forged_poly = inf
    else:
        divisor_resultant_forged_poly = divisor_resultant_forged_poly[0]

    forged = {
        "forged_lognorm": forged_poly.stats.lognorm,
        "forged_alpha": forged_poly.stats.alpha,
        "forged_E-score": forged_poly.stats.E,
        "forged_MurphyE": forged_poly.stats.MurphyE,
        "forged_divisor_resultant": divisor_resultant_forged_poly,
    }
    return df, forged


def load_all_data_candidates(sizes, path):
    dfs_sizes = []
    forged_sizes = []
    for size in sizes:
        path_digit = path / f"{size}"
        config = ConfigPipeline.unserialize(path_digit)
        data_size, forged_size = load_data_candidates(config)
        dfs_sizes.append(data_size)
        forged_sizes.append(forged_size)

    df = pd.concat(dfs_sizes, keys=sizes, names=["num_digits"])
    keys = forged_sizes[0].keys()
    all_forged_dict = {key: [d[key] for d in forged_sizes] for key in keys}
    forged_df = pd.DataFrame(all_forged_dict, index=pd.Index(sizes, name="num_digits"))
    return df, forged_df


#######04_las
def load_data_las(config):
    try:
        return Manifest.load("las", config.path_manifest_las).dict["avg_relations"]
    except FileNotFoundError:
        return None


def load_all_data_las_forged(sizes, path):
    avgs = []
    for size in sizes:
        path_digit = path / f"{size}"
        config = ConfigPipeline.unserialize(path_digit)
        avgs.append(load_data_las(config))
    return pd.Series(avgs, index=pd.Index(sizes, name="num_digits"))


#########05_linalg
def load_properties_matrix(config):
    data = Manifest.load("linalg", config.path_manifest_linalg).dict
    return {
        "nrows": data["shape"][0],
        "ncols": data["shape"][1],
        "density": data["density"],
        "nrows_block": data["shape_block"][0],
        "ncols_block": data["shape_block"][1],
        "density_block": data["density_block"],
    }


def load_all_data_properties_matrix(sizes, path):
    records = []
    for size in sizes:
        path_digit = path / f"{size}"
        config = ConfigPipeline.unserialize(path_digit)
        records.append(load_properties_matrix(config))
    return pd.DataFrame.from_records(records, index=pd.Index(sizes, name="num_digits"))


def load_time_linalg(config):
    return Manifest.load("linalg", config.path_manifest_linalg).dict["total_time"]


def load_all_times_linalg(sizes, path):
    times = []
    for size in sizes:
        path_digit = path / f"{size}"
        config = ConfigPipeline.unserialize(path_digit)
        times.append(float(load_time_linalg(config)))
    return pd.Series(times, index=pd.Index(sizes, name="num_digits"))


###########BASELINE#########


def load_all_cado_parameters(sizes, path):
    all_parameters = []
    for size in sizes:
        path_digit = path / f"{size}_baseline"
        config = ConfigBaseline.unserialize(path_digit)
        path_params = config.path_parameters_cado / "factor" / f"params.c{size}"
        param_dict = parse_polyselect_params_from_path(path_params)
        params_clean = {}
        for step in param_dict:
            for key, value in param_dict[step].items():
                params_clean[key] = value
        all_parameters.append(params_clean)
    return pd.DataFrame.from_records(
        all_parameters, index=pd.Index(sizes, name="num_digits")
    )


def load_data_cado_poly(config, size):
    cado_poly = import_from_cado_file(
        config.path_cado.parent / "parameters" / "polynomials" / f"c{size}.poly"
    )
    cado_poly.compute_score()

    cado = {
        "cado_lognorm": cado_poly.stats.lognorm,
        "cado_alpha": cado_poly.stats.alpha,
        "cado_E-score": cado_poly.stats.E,
        "cado_MurphyE": cado_poly.stats.MurphyE,
        "cado_Y0": cado_poly.g[0],
        "cado_Y1": cado_poly.g[1],
    }

    return cado


def load_all_data_cado_polys(sizes, path):
    all_data = []
    for size in sizes:
        path_digit = path / f"{size}_baseline"
        config = ConfigBaseline.unserialize(path_digit)
        all_data.append(load_data_cado_poly(config, size))
    keys = all_data[0].keys()
    flattened = {key: [d[key] for d in all_data] for key in keys}
    return pd.DataFrame(flattened, index=pd.Index(sizes, name="num_digits"))


########Load las results for baseline######


def load_all_data_las_baseline(sizes, path):
    avgs = []
    for size in sizes:
        path_digit = path / f"{size}_baseline"
        config = ConfigBaseline.unserialize(path_digit)
        avgs.append(load_data_las(config))
    return pd.Series(avgs, index=pd.Index(sizes, name="num_digits"))


###### Load linalg results for baseline
def load_all_timings_linalg_baseline(sizes, path):
    timings = []
    for size in sizes:
        path_digit = path / f"{size}_baseline"
        config = ConfigBaseline.unserialize(path_digit)
        path_log_bwc = config.path_log_bwc
        timings.append(parse_log_bwc(path_log_bwc))
    df = pd.DataFrame.from_records(timings, index=pd.Index(sizes, name="num_digits"))
    df["total"] = df[df.columns].sum(axis=1)
    return df


def run_mf_scan_on_all_blocks(path, h_side, v_side):
    for h in range(h_side):
        for v in range(v_side):
            path_block = path / f"random_matrix.{h_side}x{v_side}.h{h}.v{v}.bin"
            mf_scan2(["--mfile", path_block])


def run_mf_scan_on_all_blocks_on_all_sizes(sizes, path_workdir_root):
    for size in sizes:
        path_digit = path_workdir_root / f"{size}_baseline"
        config = ConfigBaseline.unserialize(path_digit)
        path_blocks = config.path_workdir_linalg / f"random_matrix.{config.grid_thread}"
        h, v = config.grid_thread.split("x")[0], config.grid_thread.split("x")[1]
        run_mf_scan_on_all_blocks(path_blocks, int(h), int(v))


def load_blocks_properties(path, h_side, v_side):
    all_nrows = []
    all_ncols = []
    all_densities = []
    for h in range(h_side):
        for v in range(v_side):
            path_block = path / f"random_matrix.{h_side}x{v_side}.h{h}.v{v}.bin"
            nrows, ncols, density_block_per_row = compute_shape_and_density(path_block)
            all_nrows.append(nrows)
            all_ncols.append(ncols)
            all_densities.append(density_block_per_row)

    index = pd.MultiIndex.from_tuples(
        [(h, v) for h in range(h_side) for v in range(v_side)], names=["h", "v"]
    )
    return pd.DataFrame(
        {"nrows": all_nrows, "ncols": all_ncols, "density": all_densities}, index=index
    )


def load_all_block_properties(sizes, path_workdir_root):
    all_data = []
    for size in sizes:
        path_digit = path_workdir_root / f"{size}_baseline"
        config = ConfigBaseline.unserialize(path_digit)
        path_blocks = config.path_workdir_linalg / f"random_matrix.{config.grid_thread}"
        h, v = config.grid_thread.split("x")[0], config.grid_thread.split("x")[1]
        all_data.append(load_blocks_properties(path_blocks, int(h), int(v)))
    return pd.concat(all_data, keys=sizes, names=["num_digits"])
