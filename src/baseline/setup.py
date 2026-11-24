import logging
import os
import pathlib
import sys

from baseline.config_baseline import ConfigBaseline
from rsa_estimator.config import load_config_from_cado_parameter_file
from rsa_estimator.logging import logged_step

LOGGER = logging.getLogger(__name__)


@logged_step("00_setup_baseline", baseline=True)
def setup_baseline(num_digits, path_workdir_root_override=None):
    # Select the baseline config for this digit count.
    try:
        path_configs = os.environ["PATH_CONFIGS_BASELINE"]
    except KeyError:
        raise OSError("Environment Variable PATH_CONFIGS_BASELINE is not set") from None

    path_config_baseline = pathlib.Path(path_configs) / f"{num_digits}.json5"
    if not path_config_baseline.exists():
        raise FileNotFoundError(
            f"Baseline config {path_config_baseline} (selected from PATH_CONFIGS_BASELINE) does not exist"
        )
    config = ConfigBaseline.load_from_file(path_config_baseline)

    config.num_digits = num_digits

    # Set the path to the cado installation
    try:
        path_cado = os.environ["CADO_BUILD_DIR"]
    except KeyError:
        raise OSError("Environment Variable CADO_BUILD_DIR is not set")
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
    path_workdir = path_workdir_root / f"{num_digits}_baseline"
    config.set_workdir(path_workdir)

    # # Set the path of the reference polynomial from cado (useful if we do some comparisons)
    try:
        path_cado_polynomial = os.environ["PATH_CADO_POLYNOMIALS"]
    except KeyError:
        raise OSError("Environment Variable PATH_CADO_POLYNOMIALS is not set")
    path_cado_polynomial = pathlib.Path(path_cado_polynomial) / f"c{num_digits}.poly"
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

    # serialize the config object in the workdir
    config.serialize(path_workdir)

    LOGGER.debug(f"{type(config)}")
    return config


def runner_setup_baseline(num_digits=None, path_workdir_root=None):
    if num_digits is None:
        num_digits = int(sys.argv[1])
    setup_baseline(num_digits, path_workdir_root)
