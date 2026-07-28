import json
import pandas as pd

from rsa_estimator.parsing.parse_polyselect import load_csv_polyselect, parse_polyselect_time
from rsa_estimator.pipeline.forging import smallest_factor_resultant
from rsa_estimator.pipeline.manifest import Manifest
from rsa_estimator.polynomial import import_from_cado_file
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline


def load_sizes(path):
    with open(path, "r") as f:
        return json.load(f)["sizes"]


###########PIPELINE#########
#### 01_polyselect ###

def load_data_polyselect(config):
    """ Returns both the csv and the timings"""
    return load_csv_polyselect(config.path_polyselect_csv), Manifest.load("polyselect", config.path_manifest_polyselect)


def load_all_data_polyselect(sizes, path):
    csvs, manifests = [], []
    for size in sizes:
        path_digit = path / f"{size}" /
        config = ConfigPipeline.unserialize(path_digit)
        csv, manifest = load_data_polyselect(config)
        csvs.append(csv)
        manifests.append(manifest)
    df = pd.concat(csvs, keys=sizes, names=["num_digits"])
    timings = {
        "time_total_cpu": [manifest.dict["time total cpu"] for manifest in manifests],
        "time_sopt": [manifest.dict["time sopt"]]
    }
    df_timings = pd.DataFrame(timings, index=pd.Index(sizes, name='num_digits'))
    return df, df_timings




### 02_estimations ###

def load_estimations(config):
    """Returns both estimations"""
    with open(config.path_estimation_lognorm, "r") as f:
        estimations = json.load(f)
    with open(config.path_estimation_alpha, "r") as f:
        estimations = estimations.update(json.load(f))
    return estimations


def load_all_estimations(sizes, path):
    data = {
        "lognorms": [],
        "alpha": []
    }
    for size in sizes:
        path_digit = path / f"{size}" /
        config = ConfigPipeline.unserialize(path_digit)
        estimations_digits = load_estimations(config)
        data["lognorm"].append(estimations_digits["estimation_lognorm"])
        data["alpha"].append(estimations_digits["estimation_alpha"])
    return pd.DataFrame(data, index=pd.Index(sizes, name='num_digits'))



### 03_forging
"""Returns a df containing all the data on candidates, and the characteristics of the forged polynimoal"""
def load_data_candidates(config):
    # retrieves the number of candidates
    n_candidates = Manifest.load("forging", config.path_manifest_forging).dict["n_candidates"]

    polynomial_files = [config.path_folder_candidates / f"{i}" / "forged.poly" for i in range(n_candidates)]
    polynomials = [import_from_cado_file(file) for file in polynomial_files]
    for p in polynomials:
        p.compute_score()

    data_polynomials = []
    for i in range(n_candidates):
        data_polynomials.append([polynomials[i].stats.lognorm, polynomials[i].stats.alpha, polynomials[i].stats.MurphyE, polynomials[i].compute_resultant()])

    df = pd.DataFrame.from_records(data_polynomials, columns=["lognorm", "alpha", "MurphyE", 'resultant'])

    df["divisor_resultant"] = [smallest_factor_resultant(file) for file in polynomial_files]

    forged_poly = import_from_cado_file(config.path_forged_poly)
    forged_poly.compute_score()

    forged = {
        "lognorm":[forged_poly.stats.lognorm],
        "alpha" : [forged_poly.stats.alpha],
        "MurphyE": [forged_poly.stats.MurphyE],   # packing values in lists is useful for later conversion to DataFrames
    }
    return df, forged


def load_all_data_candidates(sizes, path):
    dfs_sizes = []
    forged_sizes = []
    for size in sizes:
        path_digit = path / f"{size}" /
        config = ConfigPipeline.unserialize(path_digit)
        data_size, forged_size = load_data_candidates(config)
        dfs_sizes.append(data_size)
        forged_sizes.append(forged_size)

    df = pd.concat(dfs_sizes, keys=sizes, names=["num_digits"])
    keys = forged_sizes[0].keys()
    all_forged_dict = {
        key: [d[key] for d in forged_sizes] for key in  keys
    }
    forged_df = pd.DataFrame(all_forged_dict, index=pd.Index(sizes, name='num_digits'))
    return df, forged_df


#######04_las
def load_data_las(config):
    return Manifest.load("las", config.path_manifest_load).dict["avg_relations"]

def load_all_data_las(sizes, path):
    avgs = []
    for size in sizes:
        path_digit = path / f"{size}" /
        config = ConfigPipeline.unserialize(path_digit)
        avgs.append(load_data_las(config))
    return pd.Series(avgs, index=pd.Index(sizes, name='num_digits'))



###########BASELINE#########
def load_data_cado_poly(config):
    cado_poly = import_from_cado_file(config.path_forged_poly)
    cado_poly.compute_score()

    cado = {
        "lognorm":[cado_poly.stats.lognorm],
        "alpha" : [cado_poly.stats.alpha],
        "MurphyE": [cado_poly.stats.MurphyE],   # packing values in lists is useful for later conversion to DataFrames
    }

    return cado


def load_all_data_cado_polys(sizes, path):
    all_data = []
    for size in sizes:
        path_digit = path / f"{size}"
        config = ConfigPipeline.unserialize(path_digit)
        all_data.append(load_data_cado_poly(config))
    keys = all_data[0].keys()
    flattened = {
        key : [d[key] for d in all_data] for key in keys
    }
    return pd.DataFrame(flattened, index=pd.Index(sizes, name="num_digits"))
