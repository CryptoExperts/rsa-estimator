import logging
import re
import sys

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

LOGGER_LAS = logging.getLogger("rsa_estimator.pipeline.las")

def parse_log_las(file):
    stats_relations = parse_relations_las(file)
    timings = parse_time_las(file)
    return stats_relations, timings


def parse_relations_las(log_file):
    numbers = []
    special_qs = []
    with open(log_file, "r") as f:
        for line in f:
            m = re.match(r"#\s+(\d+)\s+relation\(s\)", line)
            if m:
                numbers.append(int(m.group(1)))
                continue
            m = re.match(r"#\s+for special-q: (\d+)", line)
            if m:
                special_qs.append(int(m.group(1)))
    assert len(special_qs) == len(numbers), f"{len(special_qs)} vs {len(numbers)}"
    return {"special_q": special_qs, "relations": numbers}


def parse_time_las(file):
    TOTAL_CPU_TIME_RE = re.compile(
        r"""
        ^\#\s+Total\s+cpu\s+time\s+
        (?P<cpu_time>[0-9.]+)s,\s+
        useful\s+(?P<useful_time>[0-9.]+)s\s+
        \[
            norm\s+(?P<norm_side0>[0-9.]+)
            \+
            (?P<norm_side1>[0-9.]+),\s+
            sieving\s+(?P<sieving_total>[0-9.]+)\s+
            \(
                (?P<sieving_side0>[0-9.]+)
                \+
                (?P<sieving_side1>[0-9.]+)
                \s+\+\s+
                (?P<sieving_other>[0-9.]+)
            \),\s+
            factor\s+(?P<factor_total>[0-9.]+)\s+
            \(
                (?P<factor_side0>[0-9.]+)
                \+
                (?P<factor_side1>[0-9.]+)
                \s+\+\s+
                (?P<factor_mixed>[0-9.]+)
            \),\s+
            rest\s+(?P<bookkeeping>[0-9.]+)
        \],\s+
        wasted\+waited\s+(?P<wasted_waited>[0-9.]+)s,\s+
        rest\s+(?P<remaining_time>-?[0-9.]+)s
        $
        """,
        re.VERBOSE,
    )

    with open(file, "r") as f:
        for line in f:
            m = re.match(TOTAL_CPU_TIME_RE, line)
            if m:
                return {
                    "total": float(m.group("cpu_time")),
                    "useful":{
                        "total": float(m.group("useful_time")),
                        "norm": {
                            "total": float(m.group("norm_side0")) + float(m.group("norm_side1")),
                            0: float(m.group("norm_side0")),
                            1: float(m.group("norm_side1"))
                        },
                        "sieving": {
                            "total": float(m.group("sieving_total")),
                            0: float(m.group("sieving_side0")),
                            1: float(m.group("sieving_side1")),
                            "other": float(m.group("sieving_other"))
                        },
                        "cofactoring": {
                            "total": float(m.group("factor_total")),
                            0: float(m.group("factor_side0")),
                            1: float(m.group("factor_side1")),
                            "mixed": float(m.group("factor_mixed"))
                        },
                        "bookkeeping": float(m.group("bookkeeping")),
                    },
                    "wasted+waited": float(m.group("wasted_waited")),
                    "rest": float(m.group("remaining_time")),
                }

    raise ValueError("Failed to parse the timings in the relation file")




def plot_relations(file_real_relations, file_forged_relations, out_file):
    data_cado = (
        pd.DataFrame.from_dict(parse_log_las(file_real_relations)[0])
        .sort_values("special_q")
        .reset_index(drop=True)
    )
    data_forged = (
        pd.DataFrame.from_dict(parse_log_las(file_forged_relations)[0])
        .sort_values("special_q")
        .reset_index(drop=True)
    )
    avg_real = data_cado["relations"].mean()
    avg_forged = data_forged["relations"].mean()

    LOGGER_LAS.info(
        f"Polynomial {file_real_relations} has an average of {avg_real} relations, while Polynomial {file_forged_relations} has an average of {avg_forged} relations"
    )

    plt.clf()
    sns.lineplot(data=data_cado, x="special_q", y="relations", label="cado")
    sns.lineplot(data=data_forged, x="special_q", y="relations", label="forged")
    plt.title(f"{avg_real:.2f} relations (Cado) vs {avg_forged:.2f} (Ours)")
    plt.savefig(out_file)


def cli():
    if len(sys.argv) != 4:
        print(f"Usage: {sys.argv[0]} <real_relations> <forged_relations> <png_file>")
        sys.exit(1)

    real_file = sys.argv[1]
    forged_file = sys.argv[2]
    plot_file = sys.argv[3]
    plot_relations(real_file, forged_file, plot_file)
