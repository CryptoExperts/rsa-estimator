from pathlib import Path

from benches.loaders import load_all_data_las_baseline

HERE = Path(__file__).resolve().parent

sizes = list(range(105, 166, 5))
workdir = (
    HERE.parent.parent / "reproducibility_results" / "full_runs_small_moduli-z_burei1"
)

yields = load_all_data_las_baseline(sizes, workdir)
yields.rename("baseline").to_csv("baseline_yields.csv", index_label="num_digits")
