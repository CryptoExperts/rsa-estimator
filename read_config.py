import json
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent


def _load_config(command, filename="config.json"):
    with open(CONFIG_DIR / filename, "r") as f:
        data = json.load(f)

    config = data[command]

    extra_args = []

    for key, value in config["extra"].items():
        if type(value) != bool:  
            extra_args += [f"-{key}", value]
        elif value:
            extra_args += [f"-{key}"]

    required = tuple(config["required"].values())

    return *required, extra_args

    
def load_config_polyselect(filename="config.json"):
    return _load_config("polyselect", filename)


def load_config_polyselect_ropt(filename="config.json"):
    return _load_config("polyselect_ropt", filename)



    
    