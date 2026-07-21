import sys
import logging
import os
import pathlib

from rsa_estimator.config import load_config_from_cado_parameter_file

from .config_pipeline import ConfigPipeline

LOGGER = logging.getLogger(__name__)





def setup_pipeline(num_digits, path_workdir_root_override=None):
    # Lookup the pipeline config
    try:
        path_config_pipeline = os.environ["PATH_CONFIG_PIPELINE"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_CONFIG_PIPELINE is not set")

    path_config_pipeline = pathlib.Path(path_config_pipeline)
    if not path_config_pipeline.exists():
        raise FileNotFoundError(f"File {path_config_pipeline} (set in PATH_CONFIG_PIPELINE) does not exists")
    config = ConfigPipeline.load_from_file(path_config_pipeline)

    config.num_digits = num_digits

    # Set the path to the cado installation
    try:
        path_cado = os.environ["CADO_BUILD_DIR"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_CONFIG_PIPELINE is not set")
    path_cado_build = pathlib.Path(path_cado)
    if not path_cado_build.exists():
        raise FileNotFoundError(f"Folder {path_cado_build} (set in CADO_BUILD_DIR) does not exists")
    config.set_path_cado(path_cado_build)


    # Load the cado config for this modulus size
    path_cado_config_file = (
        path_cado_build.parent / f"parameters/factor/params.c{num_digits}"
    )
    LOGGER.info(
        f"Loading of the config for cado for {num_digits} in {path_cado_config_file}"
    )
    if not path_cado_config_file.exists():
        raise FileNotFoundError(f"File {path_cado_config_file} (set with CADO_BUILD_DIR) does not exists")
    setattr(config, "cado_configs",load_config_from_cado_parameter_file(
        path_cado_config_file
    ))


    if path_workdir_root_override is None:
        # Set the wordir for this run. Append the num digits
        try:
            path_workdir_root = os.environ["PATH_WORKDIR_PIPELINE"]
        except KeyError:
            raise EnvironmentError("Environment Variable PATH_WORKDIR is not set")
    else:
        path_workdir_root = path_workdir_root_override
    path_workdir_root = pathlib.Path(path_workdir_root)
    path_workdir = path_workdir_root / f"{num_digits}"
    path_workdir.mkdir(parents=True, exist_ok=True)
    config.set_workdir(path_workdir)


    # Set the path of the reference polynomial from cado (useful if we do some comparisons)
    path_cado_polynomial = path_cado_build.parent / "parameters" / "polynomials" / f"c{num_digits}.poly"
    if not path_cado_polynomial.exists():
        raise FileNotFoundError(f"The polynomial at {path_cado_polynomial} does not exists")

    setattr(config, "path_cado_polynomial", path_cado_polynomial)

    # Set the path to save the figures
    path_figures = path_workdir_root.parent / "figures"
    path_figures.mkdir(exist_ok=True)
    setattr(config, "path_figures", path_figures)


    # serialize the config object in the workdir
    config.serialize(path_workdir)
    return config



def runner_setup():
    setup_pipeline(int(sys.argv[1]))
