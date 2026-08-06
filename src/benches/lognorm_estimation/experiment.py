import pathlib

from benches.utils import load_config_from_env_and_num_digits


def create_config(num_digits):
    path_workdir = pathlib.Path(__file__).parent / "data"
    path_workdir.mkdir(exist_ok=True)
    config =  load_config_from_env_and_num_digits(num_digits, path_workdir)
    return config
