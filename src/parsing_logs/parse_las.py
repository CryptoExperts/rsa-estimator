import logging
import re
import sys

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

LOGGER_LAS = logging.getLogger("rsa_estimator.pipeline.las")


def parse_log_las(log_file):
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


def plot_relations(file_real_relations, file_forged_relations, out_file):
    data_cado = (
        pd.DataFrame.from_dict(parse_log_las(file_real_relations))
        .sort_values("special_q")
        .reset_index(drop=True)
    )
    data_forged = (
        pd.DataFrame.from_dict(parse_log_las(file_forged_relations))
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


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(f"Usage: {sys.argv[0]} <real_relations> <forged_relations> <png_file>")
        sys.exit(1)

    real_file = sys.argv[1]
    forged_file = sys.argv[2]
    plot_file = sys.argv[3]
    plot_relations(real_file, forged_file, plot_file)
