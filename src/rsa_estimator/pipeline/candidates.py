"""Run the estimator on several independently stored forged candidates."""

import copy
import hashlib
import json
import logging
import math
import os
import pickle
import shutil
from pathlib import Path

from rsa_estimator.logging import logged_step
from rsa_estimator.polynomial import import_from_cado_file
from rsa_estimator.theory_data import load_theory_data

from .config_pipeline import load_config_for_runners
from .filtering import runner_filtering
from .las import runner_las_duplicate_removal
from .linalg import runner_linalg
from .manifest import Manifest, update_manifest
from .report import compile_report, load_data_from_manifests, load_timings_estimator

LOGGER = logging.getLogger(__name__)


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
        / "candidate_runs"
        / f"candidate_{candidate['id']}_{digest.hexdigest()[:16]}"
    )


def prepare_candidate(config, candidate, root):
    isolated = copy.deepcopy(config)
    isolated.allow_erasing_previous_data = True
    isolated.set_workdir(root / str(config.num_digits))
    for attr in (
        "path_manifest_estimation",
        "path_manifest_polyselect",
        "path_estimation_alpha",
        "path_estimation_lognorm",
    ):
        shutil.copyfile(getattr(config, attr), getattr(isolated, attr))
    shutil.copyfile(candidate["path"], isolated.path_forged_poly)
    update_manifest(
        isolated, "forging", dict={k: v for k, v in candidate.items() if k != "path"}
    )
    isolated.serialize(isolated.workdir)
    return isolated


def compile_candidate_report(config, records, ranking):
    rows, details = [], []
    theory = load_theory_data(config.num_digits)
    LOGGER.info(
        "Published results: %s",
        "included" if theory is not None else "not available for this digit count",
    )
    for rank, record in enumerate(records, 1):
        LOGGER.info("Loading candidate %s (%d/%d)", record["id"], rank, len(records))
        candidate_config = type(config).unserialize(
            Path(record["root"]) / str(config.num_digits)
        )
        data = load_data_from_manifests(candidate_config)
        times = load_timings_estimator(candidate_config)
        stats, las, matrix = data["forging"], data["las"], data["linalg"]
        rows.append(
            f"| {rank} | {record['id']} | {stats['MurphyE']} | {stats['lognorm']} | {stats['alpha']} | "
            f"{las['avg_relations']} | {las['total_estimated_unique_relations']} | "
            f"{matrix['shape'][0]} × {matrix['shape'][1]} | {matrix['density']} | {matrix.get('total_time', 'N/A')} |"
        )
        report = compile_report(data, times, theory=theory)
        report = "\n".join(
            "#" + line if line.startswith("## ") else line
            for line in report.splitlines()
        )
        details.append(f"## Candidate {record['id']} (rank {rank})\n\n{report}")
        if "path_roots" in stats:
            roots = ", ".join(
                f"{prime}:{roots}"
                for prime, roots in zip(stats["path_primes"], stats["path_roots"])
            )
            details[-1] += (
                f"\nPath {stats['path_id']}: winner of {stats['n_candidates_tested']} candidates.\n\n"
                f"Root counts (prime:count): {roots}.\n"
            )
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
        "| Rank | Candidate ID | Murphy E | Lognorm | Alpha | Relations / special-q | Estimated unique relations | Matrix rows × columns | Density | Krylov seconds / iteration |\n"
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |\n"
        + "\n".join(rows)
        + "\n\n## Shared preparation timings\n\nThese steps run once for all candidates.\n\n| Step | Wall-clock seconds |\n| --- | ---: |\n"
        + shared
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
    for candidate in candidates[:count]:
        root = candidate_root(config, candidate)
        completion = root / "completed.json"
        if completion.exists():
            isolated = type(config).unserialize(root / str(config.num_digits))
            load_data_from_manifests(isolated)  # Verify reusable results still exist.
        else:
            isolated = prepare_candidate(config, candidate, root)
            runner_las_duplicate_removal(config.num_digits, root)
            runner_filtering(config.num_digits, root)
            runner_linalg(config.num_digits, root)
            # Write only after all computations succeeded, even if manifests exist earlier.
            completion.write_text(json.dumps({"id": candidate["id"]}))
        records.append({"id": candidate["id"], "root": str(root.resolve())})
    write_candidate_report(config, records, ranking)
    index = Path(config.workdir) / "candidate_comparison.json"
    index.write_text(json.dumps({"ranking": ranking, "candidates": records}, indent=2))
