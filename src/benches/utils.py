import re
import os
import pathlib

from rsa_estimator.config import load_config_from_cado_parameter_file
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline





def load_config_from_env_and_num_digits(num_digits, path_workdir_root):
    """
    This function is useful for all the benches. It sets all the config and paths based on the environment variables and the cado reference for the size of digits passed in input
    """
    # Lookup the pipeline config
    try:
        path_config = os.environ["PATH_CONFIG_PIPELINE"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_CONFIG_PIPELINE is not set")

    PATH_CONFIG_PIPELINE = pathlib.Path(path_config)
    if not PATH_CONFIG_PIPELINE.exists():
        raise FileNotFoundError(f"File {PATH_CONFIG_PIPELINE} (set in PATH_CONFIG_PIPELINE) does not exists")
    config = ConfigPipeline.load_from_file(PATH_CONFIG_PIPELINE)

    # Set the number of digits of the modulus
    setattr(config, "num_digits", num_digits)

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
    if not path_cado_config_file.exists():
        raise FileNotFoundError(f"File {path_cado_config_file} (set with CADO_BUILD_DIR) does not exists")
    setattr(config, "cado_configs",load_config_from_cado_parameter_file(
        path_cado_config_file
    ))

    # Set the wordir for this run. Append the num digits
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
    return config




def iter_on_cado_polynomials(bounds):
    # Set the path to the cado installation
    try:
        path_cado = os.environ["CADO_BUILD_DIR"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_CONFIG_PIPELINE is not set")
    path_cado_build = pathlib.Path(path_cado)
    path_cado = path_cado_build.parent
    if not path_cado.exists():
        raise FileNotFoundError(f"Cado not found in {path_cado} does not exists")

    pattern_filename = re.compile(r"c(\d+)\.poly$")

    digits = []
    for file in (path_cado / "parameters" / "polynomials").iterdir():
        if file.is_file():
            match = pattern_filename.match(file.name)
            if match:
                num_digits = int(match.group(1))
                digits.append(num_digits)

    for num_digits in sorted(digits):
        if num_digits >= bounds[0] and num_digits <= bounds[1]:
            yield num_digits, path_cado / "parameters" / "polynomials"
