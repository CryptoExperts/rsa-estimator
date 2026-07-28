import json
from math import log

from .cado.parameters import parse_polyselect_params_from_path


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
        mode="estimator",
        n_sample=None,
        t=None,
        memory_margin=75,
    ):
        if t is None:
            t = "auto"
        if mode == "estimator":
            args_dict = {
                "poly": str(poly_file),
                "fb1": fb_file,
                "lim0": self.lim0,
                "lim1": self.lim1,
                "lpb0": self.lpb0,
                "lpb1": self.lpb1,
                "mfb0": self.mfb0,
                "mfb1": self.mfb1,
                "dup": True,
                "-dup-qmin": f"0,{self.qmin}",  # same than "q0",
                "I": self.I,
                "random-sample": n_sample,
                "seed": "123",
                "t": t,
                "q0": self.qmin,
                "q1": int(self.qmin) * 2,  # We take twice q0
                "out": out_file,
                "memory_margin": memory_margin,
                "adjust-strategy": 2,  # choice made in the records doc
                "sqside": 1,  # "algebraic side"
                "v": True,
            }
            for optional in ["lambda0", "lambda1"]:
                if hasattr(self, optional):
                    args_dict[optional] = getattr(self, optional)
        elif mode == "baseline":
            args_dict = {
                "poly": str(poly_file),
                "fb1": fb_file,
                "lim0": self.lim0,
                "lim1": self.lim1,
                "lpb0": self.lpb0,
                "lpb1": self.lpb1,
                "mfb0": self.mfb0,
                "mfb1": self.mfb1,
                "I": self.I,
                "t": t,
                "q0": self.qmin,
                "q1": int(self.qmin) * 2,  # We take twice q0
                "out": out_file,
                "memory_margin": memory_margin,
                "adjust-strategy": 2,  # choice made in the records doc
                "sqside": 1,  # "algebraic side"
                "v": True,
            }
            for optional in ["lambda0", "lambda1"]:
                if hasattr(self, optional):
                    args_dict[optional] = getattr(self, optional)
        else:
            raise ValueError(f"Mode {mode} is invalid. Should be either `estimator` or `baseline`")

        return compile_command_from_dict(args_dict)

    def compile_command_freerel(self, poly_file, renumber_file, t):
        freerel = {
            "poly": poly_file,
            "renumber": renumber_file,
            "pmax": 1,  # we deactivate the legacy generation of free relations, because we are only interested in the renumber table
            "lpb0": self.lpb0,
            "lpb1": self.lpb1,
            "t": t,
        }
        return compile_command_from_dict(freerel)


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
    params = parse_polyselect_params_from_path(path)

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
        key = key.split(".")[-1]
        filter[key] = value
    for key, value in params["linalg"].items():
        key = key.split(".")[-1]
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

    def compile_command_fake_rels(
        self, poly_file, renumber_file, sample_file, t, shrink_factor
    ):
        fake_rels = {
            "poly": poly_file,
            "lpb0": self.config_las.lpb0,
            "lpb1": self.config_las.lpb1,
            "q0": self.config_las.qmin,
            "q1": int(self.config_las.qmin) * 5,  # We take twice q0
            "sqside": 1,
            "allow-compsq": False,
            # for the three previous args, cf `estimate_matsize.sh` (these are the default argsd used in the script)
            "sample": f"{sample_file}",  # voir si on peut formater mieyx
            "shrink_factor": shrink_factor,
            "t": t,
            "renumber": renumber_file,
        }
        return compile_command_from_dict(fake_rels)


class ConfigFilter(Config):
    def compile_purge_command(
        self, path_purged_file, path_output, nrels, cmi, nprimes, t
    ):
        purge = {
            "out": path_purged_file,
            # "nrels": nrels,
            "keep": self.keep,
            # "col-min-index": cmi,
            # "col-max-index": nprimes,  # mimic what is happening in `estimate-matsize.sh l 405
            "t": t,
        }
        return compile_command_from_dict(purge) + [
            path_output
        ]

    def compile_merge_command(self, path_merged_file, path_purged_file, skip, t):
        purge = {
            "out": path_merged_file,
            "mat": path_purged_file,
            "skip": skip,
            "target_density": self.target_density,
            "t": t,
        }
        return compile_command_from_dict(purge)

    def compute_nprimes(self, shrink_factor):
        """Compute the "huge" upper bound of `estimate_matsize.sh` l 398
        nprimes=`echo "(2*2^$lpb0/l(2^$lpb0) + 2*2^$lpb1/l(2^$lpb1))/$shrink_factor" | bc -l | cut -d "." -f 1`
        """
        return (
            5 * (2 * 2 ** int(self.lpb0) / log(2 ** int(self.lpb0))
            + 2 * 2 ** int(self.lpb1) / log(2 ** int(self.lpb1))) / shrink_factor
        )

    def compile_replay_command(
        self, path_purged_file, path_merged_file, path_out_bin_file, path_index_file
    ):
        replay = {
            "purged": path_purged_file,
            "his": path_merged_file,
            "out": path_out_bin_file,
            "index": path_index_file,
        }
        return compile_command_from_dict(replay)


class ConfigLinalg(Config):
    def compile_krylov_command(
        self,
        path_matrix,
        grid_thread,
    ):
        path_wdir = path_matrix.parent / "krylov_wdir"
        krylov = {
            "m": self.m,
            "n": self.n,
            "prime": 2,
            "static_random_matrix": path_matrix,
            "nullspace": "left",
            "ys": f"0..{self.n}",  # Check avec Emmanuel. Diviser par 2 if interleaving is enabled ?
            "start": 0,
            "interval": 2,
            "end": 2,
            "thr": "1x1",  # we bench only one chunk
            "seed": 1,
            # "full_report": 1,
            "wdir": path_wdir,
        }
        return compile_command_from_dict(krylov)

    def compile_random_matrix_command(self, density, path_random_matrix):
        args = {"d": density, "o": path_random_matrix, "-binary": True}
        return compile_command_from_dict(args)

    def compile_mfscan2_command(self, path_random_matrix):
        args = {
            "mfile": path_random_matrix,
        }
        return compile_command_from_dict(args)
