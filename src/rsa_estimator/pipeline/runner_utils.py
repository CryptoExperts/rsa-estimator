from rsa_estimator.logging import configure_logging
import sys
import os
import pathlib
from rsa_estimator.pipeline.config_pipeline import ConfigPipeline

def load_config_for_runners():
    configure_logging(console=True, append=False, socket=True)
    num_digits = int(sys.argv[1])
    try:
        path_workdir_root = os.environ["PATH_WORKDIR_PIPELINE"]
    except KeyError:
        raise EnvironmentError("Environment Variable PATH_WORKDIR is not set")

    path_workdir_root = pathlib.Path(path_workdir_root)
    path_workdir = path_workdir_root / f"{num_digits}"
    # Load the config
    return ConfigPipeline.unserialize(path_workdir)
