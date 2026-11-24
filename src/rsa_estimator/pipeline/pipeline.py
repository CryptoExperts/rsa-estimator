import logging
import os
import pathlib
import sys

from rsa_estimator.config import load_config_from_cado_parameter_file
from rsa_estimator.logging import logged_step

from .config_pipeline import ConfigPipeline

LOGGER = logging.getLogger(__name__)


@logged_step("00_setup_pipeline", baseline=False)
def setup_pipeline(num_digits, path_workdir_root_override=None, load_cado_poly=None):
    # Lookup the pipeline config
    try:
        path_configs = os.environ["PATH_CONFIGS"]
    except KeyError:
        raise OSError("Environment Variable PATH_CONFIGS is not set") from None

    path_config_pipeline = pathlib.Path(path_configs) / f"{num_digits}.json5"
    if not path_config_pipeline.exists():
        raise FileNotFoundError(
            f"Pipeline config {path_config_pipeline} (selected from PATH_CONFIGS) does not exist"
        )
    config = ConfigPipeline.load_from_file(path_config_pipeline)

    config.num_digits = num_digits

    # Set the path to the cado installation
    try:
        path_cado = os.environ["CADO_BUILD_DIR"]
    except KeyError:
        raise OSError("Environment Variable CADO_BUILD_DIR is not set") from None
    path_cado_build = pathlib.Path(path_cado)
    if not path_cado_build.exists():
        raise FileNotFoundError(
            f"Folder {path_cado_build} (set in CADO_BUILD_DIR) does not exists"
        )
    config.set_path_cado(path_cado_build)

    if path_workdir_root_override is None:
        # Set the wordir for this run. Append the num digits
        try:
            path_workdir_root = os.environ["PATH_WORKDIR"]
        except KeyError:
            raise OSError("Environment Variable PATH_WORKDIR is not set")
    else:
        path_workdir_root = path_workdir_root_override
    path_workdir_root = pathlib.Path(path_workdir_root)
    path_workdir = path_workdir_root / f"{num_digits}"
    config.set_workdir(path_workdir)

    # # Set the path of the reference polynomial from cado (useful if we do some comparisons)
    if load_cado_poly is None:
        load_cado_poly = getattr(config, "load_reference_polynomial", True)
    if load_cado_poly:
        try:
            path_cado_polynomials = os.environ["PATH_CADO_POLYNOMIALS"]
        except KeyError:
            raise OSError("Environment Variable PATH_CADO_POLYNOMIALS is not set")
        path_cado_polynomial = (
            pathlib.Path(path_cado_polynomials) / f"c{num_digits}.poly"
        )
        if not path_cado_polynomial.exists():
            raise FileNotFoundError(
                f"The polynomial at {path_cado_polynomial} does not exists"
            )
        config.path_cado_polynomial = path_cado_polynomial

    # Set the path of cado parameters. If not specified, fall back onn the one in Cado
    try:
        path_cado_parameters = os.environ["PATH_CADO_PARAMETERS"]
    except KeyError:
        path_cado_parameters = path_cado_build.parent / "parameters/factor"
        LOGGER.warning(
            f"PATH_CADO_PARAMETERS was not specified in the environment. Falling back on the parameters available in Cado at {path_cado_parameters}"
        )

    path_cado_parameters = pathlib.Path(path_cado_parameters) / f"params.c{num_digits}"
    if not path_cado_parameters.exists():
        raise FileNotFoundError(
            f"The parameters file at {path_cado_parameters} does not exists"
        )
    config.path_cado_parameters = path_cado_parameters
    config.cado_configs = load_config_from_cado_parameter_file(path_cado_parameters)

    # Set the path of hint tables, if it exists
    try:
        path_hint_tables = os.environ["PATH_HINT_TABLES"]
    except KeyError:
        LOGGER.warning(
            "PATH_HINT_TABLES not specified in the environment. LAS will be run without it."
        )
    else:
        path_hint_table = pathlib.Path(path_hint_tables) / f"rsa{num_digits}.hint"
        if path_hint_table.exists():
            config.path_hint_table = path_hint_table
        else:
            LOGGER.warning(
                f"PATH_HINT_TABLES was specified in the environment, but none has been found for {num_digits} digits. LAS will be run without it."
            )

    # Set the path to save the figures
    # Runtime jobs may execute with a host UID that cannot write to the
    # image-owned repository. Keep figures alongside the mounted workdirs.
    path_figures = path_workdir_root / "figures"
    path_figures.mkdir(parents=True, exist_ok=True)
    config.path_figures = path_figures

    # serialize the config object in the workdir
    config.serialize(path_workdir)
    return config


def runner_setup():
    setup_pipeline(int(sys.argv[1]))
