"""Run the estimator on several independently stored forged candidates."""

import copy
import hashlib
import json
import logging
import math
import os
import pickle
import shutil
import traceback
from pathlib import Path

from rsa_estimator.benchmark_report import compile_benchmark_table
from rsa_estimator.cado.commands import PurgeError
from rsa_estimator.logging import logged_step
from rsa_estimator.workdir_paths import rebase_config, rebase_saved_paths
from rsa_estimator.parsing.parse_purge import NegativeExcess
from rsa_estimator.polynomial import import_from_cado_file
from rsa_estimator.theory_data import (
    load_theory_data,
    published_comparison,
    report_metrics,
    report_cell,
    report_section,
)

from .config_pipeline import load_config_for_runners
from .filtering import runner_filtering
from .las import runner_las_duplicate_removal
from .linalg import runner_linalg
from .manifest import Manifest, update_manifest
from .report import (
    compile_report,
    load_data_from_manifests,
    load_timings_estimator,
    load_manifest,
)

LOGGER = logging.getLogger(__name__)


STAGES = ("las", "filtering", "linalg")


def failed_stage(record):
    if record.get("failed_stage"):
        return record["failed_stage"]
    status = record.get("status", "completed")
    if status == "purge_failed":
        return "filtering"
    if status.endswith("_failed"):
        return status.removesuffix("_failed")
    return None


def candidate_failed(record):
    return failed_stage(record) is not None


def load_candidate_results(config, record, *, allow_missing=False):
    if not candidate_failed(record):
        return load_data_from_manifests(config, allow_missing=allow_missing)
    data = {
        step: load_manifest(config, step, allow_missing=allow_missing)
        for step in ("polyselect", "estimation", "forging")
    }
    failed = STAGES.index(failed_stage(record))
    for step in STAGES[: failed + 1]:
        path = getattr(config, f"path_manifest_{step}", None)
        if path is None or not path.exists():
            continue
        try:
            data[step] = Manifest.load(step, path).dict
        except (OSError, ValueError) as exc:
            LOGGER.warning(
                "Cannot read partial %s results for candidate %s: %s",
                step,
                record["id"],
                exc,
            )
    if "linalg" in data:
        # Matrix estimates may exist before the benchmark fails. Its timings
        # must not be presented as a completed benchmark.
        data["linalg"] = {
            key: data["linalg"][key]
            for key in ("shape", "density")
            if key in data["linalg"]
        }
    return data


def candidate_timings(config, record):
    times = load_timings_estimator(config)
    stage = failed_stage(record)
    if stage:
        for name in STAGES[STAGES.index(stage) :]:
            times[
                {"las": "LAS", "filtering": "Filtering", "linalg": "Linalg"}[name]
            ] = None
    return times


def compile_failed_candidate_report(record):
    stage = failed_stage(record)
    title = (
        "Purge"
        if record.get("status") == "purge_failed"
        else {"las": "LAS", "filtering": "Filtering", "linalg": "Linalg"}[stage]
    )
    report = f"### {title} failed\n\nReason: {record.get('error', '-')}\n\n"
    for label, key in (
        ("Error type", "error_type"),
        ("Stage log", "stage_log"),
        ("Python logs", "logs_directory"),
        ("CADO stderr logs", "cado_stderr_directory"),
        ("Traceback", "traceback"),
        ("Purge log", "purge_log"),
    ):
        if record.get(key):
            report += f"{label}: `{record[key]}`\n\n"
    return (
        report
        + "Remaining stages were skipped. Unavailable results are shown as N/A.\n"
    )


def compile_individual_candidate_report(config, record, data, times, theory):
    header = f"# Candidate {record['id']} — {config.num_digits} digits\n\nStatus: {record.get('status', 'completed')}.\n\n"
    if candidate_failed(record):
        metrics = "\n".join(
            f"| {label} | {value if value is not None else 'N/A'} |"
            for label, value in report_metrics(data).items()
        )
        timing_rows = "\n".join(
            f"| {label} | {value:.3f} |" if value is not None else f"| {label} | N/A |"
            for label, value in times.items()
        )
        body = compile_failed_candidate_report(record)
        body += (
            f"\n## Available results\n\n| Metric | Value |\n| --- | ---: |\n{metrics}\n"
        )
        body += f"\n## Estimator timings\n\nWall-clock seconds for completed stages.\n\n| Step | Time (seconds) |\n| --- | ---: |\n{timing_rows}\n"
        body += compile_benchmark_table([("Value", data)], theory=theory)
        body += published_comparison(data, theory)
    else:
        body = compile_report(data, times, theory=theory)
    stats = report_section(data, "forging")
    if isinstance(stats.get("path_roots"), (list, tuple)):
        roots = ", ".join(
            f"{prime}:{roots}"
            for prime, roots in zip(
                stats.get("path_primes", []), stats.get("path_roots", [])
            )
        )
        body += f"\n## Root path\n\nPath {report_cell(stats.get('path_id'))}: winner of {report_cell(stats.get('n_candidates_tested'))} candidates.\n\nRoot counts (prime:count): {roots}.\n"
    return header + body


def write_individual_candidate_report(
    config, record, data=None, times=None, theory=None
):
    if data is None:
        data = load_candidate_results(config, record, allow_missing=True)
    if times is None:
        times = candidate_timings(config, record)
    if theory is None:
        theory = load_theory_data(config.num_digits)
    path = Path(config.path_report)
    path.parent.mkdir(parents=True, exist_ok=True)
    report = compile_individual_candidate_report(config, record, data, times, theory)
    path.write_text(report, encoding="utf-8")
    record["report"] = str(path.resolve())
    LOGGER.info("Candidate %s report saved to %s", record["id"], path)
    return report


def rank_candidates(config, ranking):
    """Use the recorded candidate count, excluding stale directories from older runs."""
    if ranking not in ("reference", "highest"):
        raise ValueError("CANDIDATE_RANKING must be reference or highest")
    count = int(
        Manifest.load("forging", config.path_manifest_forging).dict["n_candidates"]
    )
    target = None
    if ranking == "reference":
        if not hasattr(config, "path_cado_polynomial"):
            raise ValueError(
                "Reference ranking requires a reference polynomial; use CANDIDATE_RANKING=highest"
            )
        reference = import_from_cado_file(config.path_cado_polynomial)
        reference.compute_score()
        target = reference.stats.MurphyE
    candidates = []
    for identifier in range(count):
        path = config.path_folder_candidates / str(identifier) / "forged.poly"
        polynomial = import_from_cado_file(path)
        polynomial.compute_score()
        stats = polynomial.stats
        if not math.isfinite(stats.MurphyE):
            raise ValueError(f"Non-finite Murphy E for candidate {identifier}")
        candidates.append(
            {
                "id": identifier,
                "path": str(path),
                "MurphyE": stats.MurphyE,
                "lognorm": stats.lognorm,
                "alpha": stats.alpha,
                "E-score": stats.E,
            }
        )
        metadata_path = path.parent / "path.json"
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text())
            for key in (
                "path_id",
                "path_primes",
                "path_roots",
                "path_alpha",
                "n_candidates_tested",
            ):
                candidates[-1][key] = metadata[key]
    candidates.sort(
        key=lambda item: (
            abs(item["MurphyE"] - target) if target is not None else -item["MurphyE"],
            item["id"],
        )
    )
    return candidates


def candidate_root(config, candidate):
    """Keep caches/results separate when the polynomial or input settings change."""
    digest = hashlib.sha256(pickle.dumps(config))
    for path in (
        candidate["path"],
        config.path_manifest_estimation,
        config.path_manifest_polyselect,
    ):
        digest.update(Path(path).read_bytes())
    if getattr(config, "path_hint_table", None):
        digest.update(Path(config.path_hint_table).read_bytes())
    return (
        Path(config.workdir)
        / "run_candidates"
        / f"candidate_{candidate['id']}_{digest.hexdigest()[:16]}"
    )


def prepare_candidate(config, candidate, root):
    isolated = copy.deepcopy(config)
    isolated.allow_erasing_previous_data = True
    isolated.set_candidate_workdir(root)
    shutil.copyfile(candidate["path"], isolated.path_forged_poly)
    update_manifest(
        isolated, "forging", dict={k: v for k, v in candidate.items() if k != "path"}
    )
    isolated.serialize(isolated.workdir)
    return isolated


def load_candidate_selection(config):
    index = Path(config.workdir) / "candidate_comparison.json"
    return rebase_saved_paths(config, json.loads(index.read_text()))


def load_candidate_config(config, record):
    """Read the flat candidate layout and previously saved nested selections."""
    record = rebase_saved_paths(config, record)
    root = Path(record["root"])
    workdir = (
        Path(record["workdir"])
        if record.get("workdir")
        else root / str(config.num_digits)
    )
    # Use the common workdir mapping rather than forcing workdir to the pickle's
    # directory: legacy pickles can intentionally redirect to migrated outputs.
    return rebase_config(
        type(config).unserialize(workdir),
        mappings=getattr(config, "_workdir_rebase", ()),
    )


def reuse_legacy_candidate(config, candidate, root):
    """Move completed downstream outputs without copying shared preparation data."""
    legacy = Path(config.workdir) / "candidate_runs" / root.name
    if not (legacy / "completed.json").exists():
        return
    old_config = type(config).unserialize(legacy / str(config.num_digits))
    load_data_from_manifests(old_config)
    isolated = prepare_candidate(config, candidate, root)
    for name in (
        "04_las",
        "05_filtering",
        "06_linalg",
        "07_report",
        "logs",
        "logs_cado_stdout",
        "logs_cado_stderr",
    ):
        source = Path(old_config.workdir) / name
        if not source.exists():
            continue
        destination = root / name
        if destination.exists():
            # Fresh candidate configs create empty output directories.
            destination.rmdir()
        shutil.move(str(source), str(destination))
    shutil.move(str(legacy / "completed.json"), str(root / "completed.json"))
    # Saved configs keep references to the common inputs under NUM_DIGITS/.
    isolated.serialize(root)
    # Previously saved selections can still load the config at the old location.
    isolated.serialize(legacy / str(config.num_digits))
    LOGGER.info("Reused completed candidate %s in %s", candidate["id"], root)


def compile_candidate_report(config, records, ranking):
    rows, details = [], []
    benchmarks = []
    theory = load_theory_data(config.num_digits)
    LOGGER.info(
        "Published results: %s",
        "included" if theory is not None else "not available for this digit count",
    )
    for rank, record in enumerate(records, 1):
        LOGGER.info("Loading candidate %s (%d/%d)", record["id"], rank, len(records))
        candidate_config = load_candidate_config(config, record)
        data = load_candidate_results(candidate_config, record, allow_missing=True)
        benchmarks.append((f"Candidate {record['id']}", data))
        times = candidate_timings(candidate_config, record)
        stats = report_section(data, "forging")
        matrix = report_section(data, "linalg")
        metrics = report_metrics(data)
        rows.append(
            f"| {rank} | {record['id']} | {report_cell(stats.get('MurphyE'))} | {report_cell(metrics['Lognorm'])} | {report_cell(metrics['Alpha'])} | "
            f"{report_cell(metrics['Relations per special-q'])} | {report_cell(metrics['Estimated unique relations'])} | "
            f"{report_cell(metrics['Matrix rows'])} × {report_cell(metrics['Matrix columns'])} | {report_cell(metrics['Matrix density'])} | {report_cell(matrix.get('total_time'))} | {record.get('status', 'completed')} |"
        )
        report = write_individual_candidate_report(
            candidate_config, record, data, times, theory
        )
        # The standalone title is replaced by the aggregate's candidate heading.
        report = "\n".join(
            "#" + line if line.startswith("## ") else line
            for line in report.splitlines()[2:]
        )
        details.append(f"## Candidate {record['id']} (rank {rank})\n\n{report}")
    rule = (
        "closest Murphy E to the reference polynomial"
        if ranking == "reference"
        else "highest Murphy E"
    )
    upstream = load_timings_estimator(config)
    shared = "\n".join(
        f"| {step} | {upstream.get(step) if upstream.get(step) is not None else 'N/A'} |"
        for step in ("Polyselect", "Estimation", "Forging")
    )
    return (
        f"# Candidate comparison — {config.num_digits} digits\n\nRanking: {rule}.\n\n"
        "Each candidate runs duplicate removal, fake-relation filtering, and the linalg block benchmark.\n\n"
        "| Rank | Candidate ID | Murphy E | Lognorm | Alpha | Relations / special-q | Estimated unique relations | Matrix rows × columns | Density | Krylov seconds / iteration | Status |\n"
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- |\n"
        + "\n".join(rows)
        + "\n\n## Shared preparation timings\n\nThese steps run once for all candidates.\n\n| Step | Wall-clock seconds |\n| --- | ---: |\n"
        + shared
        + compile_benchmark_table(benchmarks, theory=theory)
        + "\n\n"
        + "\n\n".join(details)
        + "\n"
    )


def write_candidate_report(config, records, ranking):
    path = Path(config.workdir) / "07_report" / "report.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        compile_candidate_report(config, records, ranking), encoding="utf-8"
    )
    LOGGER.info("Candidate report saved to %s", path)


@logged_step("10_candidate_comparison", baseline=False)
def runner_candidates(
    num_digits=None, path_workdir_root=None, n_candidates=None, ranking=None
):
    config = load_config_for_runners(num_digits, path_workdir_root)
    count = int(
        n_candidates
        if n_candidates is not None
        else os.environ.get("N_CANDIDATES", "1")
    )
    if count < 1:
        raise ValueError("N_CANDIDATES must be a positive integer")
    ranking = ranking or os.environ.get(
        "CANDIDATE_RANKING",
        "reference" if hasattr(config, "path_cado_polynomial") else "highest",
    )
    candidates = rank_candidates(config, ranking)
    if count > len(candidates):
        raise ValueError(
            f"Requested {count} candidates but forging produced only {len(candidates)}"
        )
    records = []
    index = Path(config.workdir) / "candidate_comparison.json"
    for candidate in candidates[:count]:
        root = candidate_root(config, candidate)
        completion = root / "completed.json"
        if not completion.exists() and not root.exists():
            reuse_legacy_candidate(config, candidate, root)
        record = {
            "id": candidate["id"],
            "root": str(root.resolve()),
            "workdir": str(root.resolve()),
            "status": "completed",
            "completed_steps": [],
        }
        if completion.exists():
            isolated = type(config).unserialize(root)
            load_data_from_manifests(isolated)
            record["completed_steps"] = list(STAGES)
        else:
            isolated = prepare_candidate(config, candidate, root)
            # Clear only generated manifests so retries cannot report stale results.
            for stage in STAGES:
                getattr(isolated, f"path_manifest_{stage}").unlink(missing_ok=True)
            for stage, runner in (
                ("las", runner_las_duplicate_removal),
                ("filtering", runner_filtering),
                ("linalg", runner_linalg),
            ):
                LOGGER.info("Candidate %s: running %s", candidate["id"], stage)
                try:
                    try:
                        runner(config.num_digits, candidate_workdir=root)
                    except SystemExit as exc:
                        if exc.code not in (None, 0):
                            raise
                    result = Manifest.load(
                        stage, getattr(isolated, f"path_manifest_{stage}")
                    ).dict
                    required = {
                        "las": ("avg_relations", "total_estimated_unique_relations"),
                        "filtering": (),
                        "linalg": ("shape", "density"),
                    }[stage]
                    if any(key not in result for key in required):
                        raise ValueError(
                            f"Incomplete {stage} results: missing required report metrics"
                        )
                except (Exception, SystemExit) as exc:
                    purge_failed = stage == "filtering" and isinstance(
                        exc, (PurgeError, NegativeExcess)
                    )
                    trace = root / "failure_traceback.log"
                    trace.write_text(traceback.format_exc(), encoding="utf-8")
                    logs = Path(isolated.workdir) / "logs"
                    prefix = {
                        "las": "05_las_duplicate_removal",
                        "filtering": "08_filtering",
                        "linalg": "09_linalg",
                    }[stage]
                    stage_logs = sorted(logs.glob(f"{prefix}_*.log"))
                    record.update(
                        status="purge_failed" if purge_failed else f"{stage}_failed",
                        failed_stage=stage,
                        error=str(exc) or repr(exc),
                        error_type=type(exc).__name__,
                        traceback=str(trace.resolve()),
                        logs_directory=str(logs),
                        cado_stderr_directory=str(
                            Path(isolated.workdir) / "logs_cado_stderr"
                        ),
                    )
                    if stage_logs:
                        record["stage_log"] = str(stage_logs[-1])
                    if purge_failed:
                        record["purge_log"] = str(isolated.path_log_purge)
                    LOGGER.warning(
                        "Candidate %s: %s failed (%s); continuing to the next candidate",
                        candidate["id"],
                        stage,
                        exc,
                    )
                    break
                else:
                    record["completed_steps"].append(stage)
            else:
                completion.write_text(json.dumps({"id": candidate["id"]}))
        write_individual_candidate_report(isolated, record)
        (root / "status.json").write_text(json.dumps(record, indent=2))
        records.append(record)
        index.write_text(
            json.dumps({"ranking": ranking, "candidates": records}, indent=2)
        )
    write_candidate_report(config, records, ranking)
    completed = sum(record["status"] == "completed" for record in records)
    LOGGER.info(
        "Candidate runs finished: %d completed, %d failed",
        completed,
        len(records) - completed,
    )
