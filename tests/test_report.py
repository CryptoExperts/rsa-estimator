from types import SimpleNamespace

from rsa_estimator.pipeline.report import compile_report, load_timings_estimator


def test_timings_select_latest_success_and_sum_substeps(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()

    def write(step, date, message):
        (logs / f"{step}_{date}_unique.log").write_text(
            f"2026-10-22 12:00:00,000 - rsa_estimator - INFO - {message}\n"
        )

    write(
        "01_reduced_polyselect",
        "20261020",
        "Completed 01_reduced_polyselect in 99.000 seconds",
    )
    write(
        "01_reduced_polyselect",
        "20261021",
        "Completed 01_reduced_polyselect in 10.250 seconds",
    )
    write(
        "01_reduced_polyselect",
        "20261022",
        "Failed 01_reduced_polyselect after 2.000 seconds",
    )
    write(
        "02_estimation_lognorm",
        "20261021",
        "Completed 02_estimation_lognorm in 1.250 seconds",
    )
    write(
        "03_estimation_alpha",
        "20261021",
        "Completed 03_estimation_alpha in 2.750 seconds",
    )
    write(
        "05_las_duplicate_removal",
        "20261021",
        "Completed 05_las_duplicate_removal in 20.000 seconds",
    )
    write(
        "06_las_two_sided", "20261021", "Completed 06_las_two_sided in 30.000 seconds"
    )
    write("09_linalg", "20261021", "Starting 09_linalg for NUM_DIGITS=250")
    timings = load_timings_estimator(SimpleNamespace(workdir=tmp_path))
    assert timings == {
        "Polyselect": 10.25,
        "Estimation": 4,
        "Forging": None,
        "LAS": 50,
        "Filtering": None,
        "Linalg": None,
    }

    report = compile_report(
        {
            "estimation": {"estimation_lognorm": 10, "estimation_alpha": -2},
            "forging": {"lognorm": 11, "alpha": -3},
            "las": {"avg_relations": 50, "total_estimated_unique_relations": 1000},
            "linalg": {"shape": [100, 90], "density": 12},
        },
        timings,
    )
    assert "## Estimator timings" in report
    assert "| Polyselect | 10.250 |" in report
    assert "| Estimation | 4.000 |" in report
    assert "| Linalg | N/A |" in report


def test_missing_logs_are_not_reported_as_zero(tmp_path):
    timings = load_timings_estimator(SimpleNamespace(workdir=tmp_path))
    assert all(value is None for value in timings.values())
