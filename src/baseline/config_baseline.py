import logging
import os
import pathlib
import pickle
import sys

import pyjson5 as json

from rsa_estimator.workdir_paths import rebase_config

LOGGER = logging.getLogger(__name__)


class ConfigBaseline:
    """Config to harness real runs of Cado"""

    def __init__(self, data):
        for key, value in data.items():
            setattr(self, key, value)

    def export_to_file(self, path_file):
        with open(path_file, "w") as f:
            json.dump(self.__dict__, f)

    @classmethod
    def load_from_file(cls, path_file):
        LOGGER.info(f"Loading the baseline config from {path_file}")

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

        self.path_folder_report = path_workdir / "report"
        self.path_folder_report.mkdir(parents=False, exist_ok=True)
        self.path_report = self.path_folder_report / "report.md"

        self.path_manifest_score = path_workdir / "score.manifest"

        self.path_folder_las = path_workdir / "las"
        self.path_folder_las.mkdir(parents=False, exist_ok=True)
        self.path_factor_base = self.path_folder_las / "factor_base.fb1.gz"
        self.path_relations = self.path_folder_las / "cado_relations.las"
        self.path_manifest_las = self.path_folder_las / "las.manifest"

        self.path_folder_filtering = path_workdir / "filtering"
        self.path_folder_filtering.mkdir(parents=False, exist_ok=True)
        self.path_fake_relations = self.path_folder_filtering / "fake_relations"
        self.path_purged_file = self.path_folder_filtering / "purged.gz"
        self.path_log_purge = self.path_folder_filtering / "purge.log"
        self.path_merged_file = self.path_folder_filtering / "history.gz"
        self.path_matrix_bin = self.path_folder_filtering / "matrix.bin"
        self.path_matrix_bin_rw = self.path_folder_filtering / "matrix.rw.bin"
        self.path_matrix_bin_cw = self.path_folder_filtering / "matrix.cw.bin"
        self.path_index_file = self.path_folder_filtering / "matrix_index.gz"
        self.path_manifest_filtering = self.path_folder_filtering / "filtering.manifest"

        self.path_folder_linalg = path_workdir / "linalg"
        self.path_folder_linalg.mkdir(parents=False, exist_ok=True)
        self.path_manifest_linalg = self.path_folder_linalg / "linalg.manifest"
        self.path_random_matrix = self.path_folder_linalg / "random_matrix.bin"
        self.path_workdir_linalg = self.path_folder_linalg / "wdir"
        self.path_workdir_linalg.mkdir(parents=False, exist_ok=True)
        self.path_log_bwc = self.path_folder_linalg / "bwc.log"

    def set_path_cado(self, path_cado):
        if hasattr(self, "path_cado") and self.path_cado != path_cado:
            LOGGER.warning(
                f"Overriding the Cado-NFS install path in the baseline config from {self.path_cado} to {path_cado}"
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


def load_config_for_runners(num_digits=None, path_workdir_root=None):
    if num_digits is None:
        num_digits = int(sys.argv[1])
    if path_workdir_root is None:
        try:
            path_workdir_root = os.environ["PATH_WORKDIR"]
        except KeyError:
            raise OSError("Environment Variable PATH_WORKDIR is not set")

    path_workdir_root = pathlib.Path(path_workdir_root)
    path_workdir = path_workdir_root / f"{num_digits}_baseline"
    # Load the config
    return rebase_config(ConfigBaseline.unserialize(path_workdir), path_workdir)
