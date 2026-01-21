import json
from pathlib import Path
from typing import Any, Optional, Tuple


def _parse_config_extra(config: dict[str, Any]) -> list[Any]:
    extra_args = []
    for key, value in config["extra"].items():
        if type(value) is not bool:
            extra_args += [f"-{key}", value]
        elif value:
            extra_args += [f"-{key}"]
    return extra_args


def load_config_polyselect(filename) -> Tuple[Optional[int], int, int, list[Any]]:
    with open(filename, "r") as f:
        data = json.load(f)

    config = data["polyselect"]

    extra_args = _parse_config_extra(config)

    required = (
        config["required"]["N"],
        config["required"]["degree"],
        config["required"]["P"],
    )

    return *required, extra_args


def load_config_polyselect_ropt(filename) -> Tuple[Optional[str], list[Any]]:
    with open(filename, "r") as f:
        data = json.load(f)

    config = data["polyselect_ropt"]
    extra_args = _parse_config_extra(config)

    return config["required"]["inputpolys"], extra_args
