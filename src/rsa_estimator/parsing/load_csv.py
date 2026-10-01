import logging
from math import ceil, log10

import pandas as pd


def load_polyselect_csv(csv_path: str, index: str = "idx") -> pd.DataFrame:
    df = pd.read_csv(csv_path)

    # Index
    if index in df.columns:
        df[index] = pd.to_numeric(df[index])
        df = df.set_index(index).sort_index()

    # Numeric coercion (everything except obvious text cols)
    for col in df.columns:
        if df[col].dtype == object:
            try:
                df[col] = pd.to_numeric(df[col])
            except ValueError:
                pass

    return df


def merge_polyselect_and_ropt(df1, df2, d):
    KEY_MAP = {
        "hash": "hash",
        "n": "n",
        "input_Y0": "opt_Y0",
        "input_Y1": "opt_Y1",
        "input_c0": "opt_c0",
        "input_c1": "opt_c1",
        "input_c2": "opt_c2",
        "input_c3": "opt_c3",
        "input_c4": "opt_c4",
        "input_c5": "opt_c5",
        "input_c6": "opt_c6",
    }

    assert 4 <= d <= 6
    overhead = 6 - d
    if overhead:
        left_on = list(KEY_MAP.values())[:-overhead]
        right_on = list(KEY_MAP.keys())[:-overhead]
    else:
        left_on = list(KEY_MAP.values())
        right_on = list(KEY_MAP.keys())

    # assert df1.shape[0] == df2.shape[0], (
    #     f"Failed to merge both sides because number of rows differs: {df1.shape[0]} vs {df2.shape[0]}"
    # )
    if df1.shape[0] == 0:
        logging.getLogger(__name__).warning("Empty dataset")

    df = df1.merge(
        df2,
        how="inner",
        left_on=left_on,
        right_on=right_on,
        validate="one_to_one",
        suffixes=["_ropt", None],
    )

    assert df1.shape[0] == df.shape[0], f"Dropped {df1.shape[0] - df.shape[0]} lines"
    return df


def load_parameters(csv_path: str):
    df_params = pd.read_csv(csv_path, index_col=0, dtype=int)
    return df_params


def merge_polyselect_and_params(df, df_params):
    num_digits_estimated = df["n"].apply(lambda x: ceil(log10(int(x))))
    df["num_digits"] = num_digits_estimated.apply(
        lambda v: df_params["num_digits"].iloc[
            (df_params["num_digits"] - v).abs().idxmin()
        ]
    )
    return df.merge(df_params, how="left", on="num_digits", validate="many_to_one")


# if __name__ == "__main__":
#     a = load_polyselect_csv(
#         "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/data/experiment_with_parameters_cado_NFS/degree_6/60_digits/polyselect.log.csv"
#     )
#     b = load_polyselect_csv(
#         "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/data/experiment_with_parameters_cado_NFS/degree_6/60_digits/polyselect_ropt.log.csv"
#     )

#     x = merge_polyselect_and_ropt(a, b, 6)
#     print(x.shape)
#     print(x)
