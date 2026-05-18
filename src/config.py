import json
from multiprocessing import Value

from parameters import _parse_polyselect_params_from_path


def compile_command_from_dict(dict):
    args = []
    for key, value in dict.items():
        if type(value) is not bool:
            args += [f"-{key}", str(value)]
        elif value:
            args += [f"-{key}"]
    return args


class Config:
    def __init__(self, data):
        for key, value in data.items():
            setattr(self, key, value)

    def compile_cmd(self):
        return compile_command_from_dict(self.__dict__)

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
    def compile_command_makefb(self, poly_file, out_fb_file, t=16):
        # t default to 16 because most of the running time is taken by gzip
        args_dict = {
            "poly": poly_file,
            "side": 1,
            "lim": self.lim1,
            "t": t,
            "out": out_fb_file,
        }
        return compile_command_from_dict(args_dict)

    def compile_command_las(
        self,
        poly_file,
        fb_file,
        out_file,
        n_sample=180,
        t=180,
        seed="123",
        memory_margin=75,  # n_samples = 180 car comme ça ça tient tout en parralèle en une fois sur kraken
    ):
        # memory_margin dimensioned for Kraken
        args_dict = {
            "poly": str(poly_file),
            "fb1": fb_file,
            "lim0": self.lim0,
            "lim1": self.lim1,
            "lpb0": self.lpb0,
            "lpb1": self.lpb1,
            "mfb0": self.mfb0,
            "mfb1": self.mfb1,
            "lambda0": self.lambda0,
            "lambda1": self.lambda1,
            "dup": True,
            "-dup-qmin": f"0,{self.qmin}",  # same than "q0",
            "I": self.I,
            "random-sample": n_sample,
            "seed": seed,
            "t": t,
            "q0": self.qmin,
            "q1": int(self.qmin) * 2,  # We take twice q0
            "out": out_file,
            "memory_margin": memory_margin,
            "adjust-strategy": 2,  # choice made in the records doc
            "sqside": 1,  # "algebraic side"
        }
        return compile_command_from_dict(args_dict)


# A table of correspondence between the parameter anmes in the the config files of Cado and the actual arguments required by the cado binaries
LUT_ARGUMENTS_POLYSELECT = {
    "nrkeep": "keep",
}


def clean_polyselect_config(config_dict):
    print(config_dict)
    # treatment of adrange
    if "adrange" in config_dict.keys():
        if "admin" not in config_dict:
            assert "admax" in config_dict
            config_dict["admin"] = int(float(config_dict["admax"])) - int(
                float(config_dict["adrange"])
            )
        elif "admax" not in config_dict:
            assert "admin" in config_dict
            config_dict["admax"] = int(float(config_dict["admin"])) + int(
                float(config_dict["adrange"])
            )
        config_dict.pop("adrange")
    else:
        assert "admin" in config_dict and "admax" in config_dict

    new_elements = {}
    keys_to_remove = []
    for key, value in config_dict.items():
        if key in LUT_ARGUMENTS_POLYSELECT:
            new_elements[LUT_ARGUMENTS_POLYSELECT[key]] = value
            keys_to_remove.append(key)
    for key in keys_to_remove:
        config_dict.pop(key)
    config_dict.update(new_elements)
    return config_dict


def load_config_from_cado_parameter_file(path):
    params = _parse_polyselect_params_from_path(path)

    polyselect = {}
    ropt = {}
    las = {}
    filter = {}
    linalg = {}
    for key, value in params["polyselect"].items():
        key = key.split(".")[-1]
        if key in ["ropteffort"]:
            ropt[key] = value
        else:
            polyselect[key] = value
    polyselect = clean_polyselect_config(polyselect)
    for key, value in params["las"].items():
        key = key.split(".")[-1]
        if key == "A":
            las["I"] = round((int(value) - 1) / 2)
        las[key] = value
    for key, value in params["filter"].items():
        filter[key] = value
    for key, value in params["linalg"].items():
        linalg[key] = value

    return ConfigsHolder(
        ConfigPolySelect(polyselect),
        ConfigRopt(ropt),
        ConfigLas(las),
        ConfigFilter(filter),
        ConfigLinalg(linalg),
    )


class ConfigsHolder:
    def __init__(
        self, config_polyselect, config_ropt, config_las, config_filter, config_linalg
    ):
        self.config_polyselect = config_polyselect
        self.config_ropt = config_ropt
        self.config_las = config_las
        self.config_filter = config_filter
        self.config_linalg = config_linalg


class ConfigFilter(Config):
    pass


class ConfigLinalg(Config):
    pass
