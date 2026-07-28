import re
import os
import pathlib

from rsa_estimator.pipeline.pipeline import setup_pipeline



def load_config_from_env_and_num_digits(num_digits, path_workdir_root):
    """
    This function is useful for all the benches. It sets all the config and paths based on the environment variables and the cado reference for the size of digits passed in input
    """
    setup_pipeline(num_digits, path_workdir_root)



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
