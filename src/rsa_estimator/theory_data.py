"""Optional published reference values for reports."""

import json
import os
from importlib.resources import files
from pathlib import Path

THEORY_KEYS = {
    "Lognorm": "lognorm",
    "Alpha": "alpha",
    "E-score": "E-score",
    "Relations per special-q": "nrels_nodup/sq",
    "Estimated unique relations": "total nrels_nodup",
    "Matrix rows": "nrows",
    "Matrix columns": "ncols",
    "Matrix density": "density",
}


def load_theory_data(num_digits):
    """Load optional <NUM_DIGITS>.json; absent files mean no published data.

    PATH_THEORY_DATA may override the bundled records directory. Invalid JSON
    raises an error rather than silently hiding a broken reference file.
    """
    directory = os.environ.get("PATH_THEORY_DATA")
    root = (
        Path(directory)
        if directory
        else files("benches").joinpath("records/theory_data")
    )
    path = root.joinpath(f"{int(num_digits)}.json")
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"Published data must be a JSON object: {path}")
    return data


def report_metrics(data, *, baseline=False):
    polynomial = data["score" if baseline else "forging"]
    matrix = data.get("linalg", {})
    las = data.get("las", {})
    return {
        "Lognorm": polynomial["lognorm"],
        "Alpha": polynomial["alpha"],
        "E-score": polynomial.get(
            "E-score", polynomial["lognorm"] + polynomial["alpha"]
        ),
        "Relations per special-q": las.get("avg_relations"),
        "Estimated unique relations": las.get("total_estimated_unique_relations"),
        "Matrix rows": matrix.get("shape", [None, None])[0],
        "Matrix columns": matrix.get("shape", [None, None])[1],
        "Matrix density": matrix.get("density"),
    }


def published_comparison(data, theory, *, baseline=False):
    if theory is None:
        return ""
    rows = []
    for label, value in report_metrics(data, baseline=baseline).items():
        published = theory.get(THEORY_KEYS[label])
        rows.append(
            f"| {label} | {value if value is not None else 'N/A'} | {published if published is not None else 'N/A'} |"
        )
    measured = (
        "Baseline (reference polynomial)"
        if baseline
        else "Pipeline (forged polynomial)"
    )
    return (
        "\n## Published results comparison\n\n"
        f"| Metric | {measured} | Published |\n"
        "| --- | ---: | ---: |\n"
        + "\n".join(rows)
        + "\n\nPublished values are reproduced from the supplied theory data. "
        "N/A means the reference does not provide that metric.\n"
    )
