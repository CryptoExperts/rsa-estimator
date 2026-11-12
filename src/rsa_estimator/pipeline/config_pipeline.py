import logging
import os
import pathlib
import pickle
import shutil
import sys

import pyjson5 as json

from rsa_estimator.workdir_paths import rebase_config
from rsa_estimator.cleaning import clean_logs

LOGGER = logging.getLogger(__name__)


class ConfigPipeline:
    DEFAULTS = {"allow_erasing_previous_data": False}

    def __init__(self, data):
        default_values = {**self.DEFAULTS, **data}
        for key, value in default_values.items():
            setattr(self, key, value)

        for key, value in data.items():
            setattr(self, key, value)

    def export_to_file(self, path_file):
        with open(path_file, "w") as f:
            json.dump(self.__dict__, f)

    @classmethod
    def load_from_file(cls, path_file):
        LOGGER.info(f"Loading the pipeline config from {path_file}")

        with open(path_file, "r") as f:
            data = json.load(f)
        return cls(data)

    def set_workdir(self, path_workdir):
        path_workdir = pathlib.Path(path_workdir)
        try:
            path_workdir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            if not any(entry.name != "logs" for entry in path_workdir.iterdir()):
                pass
            elif self.allow_erasing_previous_data:
                LOGGER.warning("Workdir not empty. Previous data may be erased")
                path_workdir.mkdir(parents=True, exist_ok=True)
            else:
                raise FileExistsError(
                    f"""The parameter "allow_erasing_previous_data" is set to False, and data already exists at location {path_workdir}"""
                )
        self.workdir = path_workdir

        self.path_folder_polyselect = path_workdir / "01_polyselect"
        self.path_folder_polyselect.mkdir(parents=False, exist_ok=True)
        self.path_polyselect_output = self.path_folder_polyselect / "polyselect.log"
        self.path_polyselect_csv = self.path_folder_polyselect / "polyselect.log.csv"
        self.path_manifest_polyselect = (
            self.path_folder_polyselect / "polyselect.manifest"
        )

        self.path_folder_estimations = path_workdir / "02_estimations"
        self.path_folder_estimations.mkdir(parents=False, exist_ok=True)
        self.path_estimation_lognorm = (
            self.path_folder_estimations / "estimate_lognorm.json"
        )
        self.path_folder_figures_estimation_lognorm = (
            self.path_folder_estimations / "figures"
        )
        self.path_folder_figures_estimation_lognorm.mkdir(parents=False, exist_ok=True)
        self.path_estimation_alpha = (
            self.path_folder_estimations / "estimate_alpha.json"
        )
        self.path_manifest_estimation = (
            self.path_folder_estimations / "estimations.manifest"
        )

        self.path_folder_forging = path_workdir / "03_forging"
        self.path_folder_forging.mkdir(parents=False, exist_ok=True)
        self.path_forged_poly = self.path_folder_forging / "forged.poly"
        self.path_manifest_forging = self.path_folder_forging / "forging.manifest"
        self.path_folder_candidates = self.path_folder_forging / "candidates"
        self.path_folder_candidates.mkdir(parents=False, exist_ok=True)

        self.path_score_poly_cado = path_workdir / "cado_polynomial.score"

        self._set_output_paths(path_workdir)

    def set_candidate_workdir(self, path_workdir):
        """Keep shared input paths while assigning only candidate-specific outputs."""
        self.shared_workdir = self.workdir
        self.workdir = pathlib.Path(path_workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.path_forged_poly = self.workdir / "forged.poly"
        self.path_manifest_forging = self.workdir / "candidate.manifest"
        self._set_output_paths(self.workdir)

    def _set_output_paths(self, path_workdir):
        self.path_folder_las = path_workdir / "04_las"
        self.path_folder_las.mkdir(parents=False, exist_ok=True)
        self.path_factor_base = self.path_folder_las / "factor_base.fb1.gz"
        self.path_forged_relations_unique = (
            self.path_folder_las / "forged_relations_unique.las"
        )
        self.path_forged_relations = self.path_folder_las / "forged_relations.las"
        self.path_plot_relations = self.path_folder_las / "compare_las.png"
        self.path_manifest_las = self.path_folder_las / "las.manifest"

        self.path_folder_filtering = path_workdir / "05_filtering"
        self.path_folder_filtering.mkdir(parents=False, exist_ok=True)
        self.path_fake_relations = self.path_folder_filtering / "fake_relations"
        self.path_renumber_file = self.path_folder_filtering / "renumber"
        self.path_purged_file = self.path_folder_filtering / "purged.gz"
        self.path_log_purge = self.path_folder_filtering / "purge.log"
        self.path_merged_file = self.path_folder_filtering / "history.gz"
        self.path_matrix_bin = self.path_folder_filtering / "matrix.bin"
        self.path_matrix_bin_rw = self.path_folder_filtering / "matrix.rw.bin"
        self.path_matrix_bin_cw = self.path_folder_filtering / "matrix.cw.bin"
        self.path_index_file = self.path_folder_filtering / "matrix_index.gz"
        self.path_manifest_filtering = self.path_folder_filtering / "filtering.manifest"

        self.path_folder_linalg = path_workdir / "06_linalg"
        self.path_folder_linalg.mkdir(parents=False, exist_ok=True)
        self.path_random_matrix = self.path_folder_linalg / "random_matrix.bin"
        self.path_random_matrix_rw = self.path_folder_linalg / "random_matrix.rw.bin"
        self.path_random_matrix_cw = self.path_folder_linalg / "random_matrix.cw.bin"
        self.path_log_krylov = self.path_folder_linalg / "krylov.log"
        self.path_manifest_linalg = self.path_folder_linalg / "linalg.manifest"

        self.path_folder_report = path_workdir / "07_report"
        self.path_folder_report.mkdir(parents=False, exist_ok=True)
        self.path_report = self.path_folder_report / "report.md"

    def set_path_cado(self, path_cado):
        if hasattr(self, "path_cado") and self.path_cado != path_cado:
            LOGGER.warning(
                f"Overriding the Cado-NFS install path in the pipeline config from {self.path_cado} to {path_cado}"
            )
        self.path_cado = pathlib.Path(path_cado)
        if not self.path_cado.exists():
            LOGGER.error(f"Could not find Cado-NFS installation at {self.path_cado}")
            raise FileNotFoundError

    def serialize(self, path):
        if not path.exists():
            raise ValueError(
                f"Impossible to serialize the config. Path {path} does not exists"
            )
        with open(path / "config.pickle", "wb") as f:
            pickle.dump(self, f)

    @classmethod
    def unserialize(cls, path):
        if not (path / "config.pickle").exists():
            raise ValueError(f"Config not found at path {path}")
        with open(path / "config.pickle", "rb") as f:
            return pickle.load(f)

    def clean(self, step):
        if step == "linalg":
            _remove_content_folder(self.path_folder_linalg)
        elif step == "filtering":
            _remove_content_folder(self.path_folder_filtering)
        elif step == "las":
            _remove_content_folder(self.path_folder_las)
        elif step == "forging":
            _remove_content_folder(self.path_folder_candidates)
            self.path_forged_poly.unlink(missing_ok=True)
            self.path_manifest_forging.unlink(missing_ok=True)
        elif step == "polyselect":
            _remove_content_folder(self.path_folder_polyselect)

    def clean_all(self):
        for step in ["linalg", "filtering", "las", "forging", "polyselect"]:
            self.clean(step)
        clean_logs(self.workdir)
        self.path_score_poly_cado.unlink(missing_ok=True)
        (self.workdir / "config.pickle").unlink(missing_ok=True)


def _remove_content_folder(path_folder):
    shutil.rmtree(path_folder)
    path_folder.mkdir(parents=True, exist_ok=True)


def runner_clean_step():
    step = sys.argv[2]
    config = load_config_for_runners()
    config.clean(step)


def runner_clean_all():
    config = load_config_for_runners()
    config.clean_all()


def runner_clean_logs():
    num_digits = int(sys.argv[1])
    workdir = pathlib.Path(os.environ["PATH_WORKDIR"]) / str(num_digits)
    removed = clean_logs(workdir)
    print(f"Removed {removed} log directories from {workdir}")


def load_config_for_runners(
    num_digits=None, path_workdir_root=None, *, candidate_workdir=None
):
    if candidate_workdir is not None:
        directory = pathlib.Path(candidate_workdir)
        return rebase_config(ConfigPipeline.unserialize(directory), directory)
    if num_digits is None:
        num_digits = int(sys.argv[1])
    if path_workdir_root is None:
        try:
            path_workdir_root = os.environ["PATH_WORKDIR"]
        except KeyError:
            raise OSError("Environment Variable PATH_WORKDIR is not set")

    path_workdir_root = pathlib.Path(path_workdir_root)
    path_workdir = path_workdir_root / f"{num_digits}"
    # Load the config
    return rebase_config(ConfigPipeline.unserialize(path_workdir), path_workdir)
