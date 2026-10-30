"""Optional published reference values for reports."""

import json
import os
from importlib.resources import files
from pathlib import Path
from numbers import Real
from math import isfinite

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


def report_section(data, label):
    value = data.get(label)
    return value if isinstance(value, dict) else {}


def numeric(value):
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)


def optional_sum(left, right):
    return left + right if numeric(left) and numeric(right) else None


def report_cell(value):
    """Missing values are distinct from legitimate zero results."""
    return "-" if value is None else str(value)


def report_metrics(data, *, baseline=False):
    data = data if isinstance(data, dict) else {}
    polynomial = report_section(data, "score" if baseline else "forging")
    matrix = report_section(data, "linalg")
    las = report_section(data, "las")
    shape = matrix.get("shape")
    if not isinstance(shape, (list, tuple)):
        shape = []
    e_score = polynomial.get("E-score")
    if e_score is None:
        e_score = optional_sum(polynomial.get("lognorm"), polynomial.get("alpha"))
    return {
        "Lognorm": polynomial.get("lognorm"),
        "Alpha": polynomial.get("alpha"),
        "E-score": e_score,
        "Relations per special-q": las.get("avg_relations"),
        "Estimated unique relations": las.get("total_estimated_unique_relations"),
        "Matrix rows": shape[0] if len(shape) > 0 else None,
        "Matrix columns": shape[1] if len(shape) > 1 else None,
        "Matrix density": matrix.get("density"),
    }


def published_comparison(data, theory, *, baseline=False):
    if theory is None:
        return ""
    rows = []
    for label, value in report_metrics(data, baseline=baseline).items():
        published = theory.get(THEORY_KEYS[label])
        rows.append(f"| {label} | {report_cell(value)} | {report_cell(published)} |")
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
        "A dash means that metric is unavailable.\n"
    )
