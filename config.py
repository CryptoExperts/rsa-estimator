import json

from parameters import _parse_polyselect_params_from_path


class Config:
    def __init__(self, data):
        for key, value in data.items():
            setattr(self, key, value)

    def compile_cmd(self):
        args = []
        for key, value in self.__dict__.items():
            if type(value) is not bool:
                args += [f"-{key}", value]
            elif value:
                args += [f"-{key}"]
        return args

    def update_n_threads(self, t):
        setattr(self, "t", t)


class ConfigPolySelect(Config):
    pass


class ConfigRopt(Config):
    pass


def load_config_polyselect_from_rsa_estimator(
    filename,
):
    with open(filename, "r") as f:
        data = json.load(f)

    if "polyselect" in data:
        params_polyselect = data["polyselect"]["required"]
        if "extra" in data["polyselect"]:
            extra = data["polyselect"]["extra"]
            params_polyselect.update(extra)
        config_polyselect = ConfigPolySelect(params_polyselect)
    else:
        config_polyselect = None

    if "polyselect_ropt" in data:
        params_ropt = data["polyselect_ropt"]["required"]
        if "extra" in data["polyselect_ropt"]:
            extra = data["polyselect_ropt"]["extra"]
            params_ropt.update(extra)
        config_ropt = ConfigRopt(params_ropt)
    else:
        config_ropt = None

    return config_polyselect, config_ropt


class ConfigLas(Config):
    pass


def load_config_from_cado_parameter_file(path):
    params = _parse_polyselect_params_from_path(path)

    polyselect = {}
    ropt = {}
    las = {}
    for key, value in params["polyselect"].items():
        key = key.split(".")[-1]
        if key in ["ropteffort"]:
            ropt[key] = value
        else:
            polyselect[key] = value
    for key, value in params["las"].items():
        key = key.split(".")[-1]
        las[key] = value

    return ConfigsHolder(ConfigPolySelect(polyselect), ConfigRopt(ropt), ConfigLas(las))


class ConfigsHolder:
    def __init__(self, config_polyselect, config_ropt, config_las):
        self.config_polyselect = config_polyselect
        self.config_ropt = config_ropt
        self.config_las = config_las
