import hashlib
import json
import logging
import os
import pathlib
from math import log

from .cado.parameters import parse_polyselect_params_from_path
from .cado.paths import get_cado_source_dir


def effective_las_memory_margin(config):
    """Cap the configured LAS memory margin according to the host's RAM."""
    ram_gib = (os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")) / (1 << 30)
    return min(int(getattr(config, "memory_margin", 55)), max(8, int(ram_gib * 0.08)))


def compile_command_from_dict(dict):
    args = []
    for key, value in dict.items():
        if value is None:
            continue
        if type(value) is not bool:
            args += [f"-{key}", str(value)]
        elif value:
            args += [f"-{key}"]
    return args


def compile_command_from_dict_for_perl(dict):
    args = []
    for key, value in dict.items():
        if value is None:
            continue
        if type(value) is not bool:
            args += [f"{key}={value}"]
        elif value:
            args += [f"{key}"]
    return args


class Config:
    def __init__(self, data):
        for key, value in data.items():
            setattr(self, key, value)

    def compile_cmd(self):
        return compile_command_from_dict(self.__dict__)

    def update_n_threads(self, t):
        self.t = t


class ConfigPolySelect(Config):
    def compile_command_polyselect(self, t):
        self.t = t
        return self.compile_cmd()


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


def default_fbc_path(poly_file, fb_file, lim1):
    key = hashlib.sha1(f"{poly_file}:{fb_file}:{lim1}".encode()).hexdigest()[:12]
    return f"/tmp/rsa_est_{os.getuid()}_{key}.fbc"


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

    def common_dict_las(
        self,
        poly_file,
        fb_file,
        out_file,
        q0,
        q1,
        memory_margin,
        n_sample=None,
        t=None,
        seed=None,
    ):
        if t is None:
            t = "auto"
        args_dict = {
            "poly": str(poly_file),
            "fb1": fb_file,
            "lim0": self.lim0,
            "lim1": self.lim1,
            "lpb0": self.lpb0,
            "lpb1": self.lpb1,
            "mfb0": self.mfb0,
            "mfb1": self.mfb1,
            "random-sample": n_sample,
            "t": t,
            "q0": q0,
            "q1": q1,
            "out": f"{out_file}_{q0}_{q1}",
            "memory-margin": memory_margin,
            "adjust-strategy": 2,  # choice made in the records doc
            "sqside": getattr(self, "sqside", 1),
            "v": True,
            "fbc": default_fbc_path(poly_file, fb_file, self.lim1),
            "seed": seed,
        }
        if hasattr(self, "A") and self.A is not None:
            args_dict.update({"A": self.A})
        elif hasattr(self, "I") and self.I is not None:
            args_dict.update({"I": self.I})
        for optional in [
            "lambda0",
            "lambda1",
            "ncurves0",
            "ncurves1",
            "bkmult",
            "bkthresh",
            "bkthresh1",
            "bkthresh2",
            "sublat",
        ]:
            if hasattr(self, optional):
                args_dict[optional] = getattr(self, optional)
        cofact = getattr(self, "file_cofact", None)
        if cofact is not None:
            cofact_path = pathlib.Path(str(cofact))
            if not cofact_path.is_absolute():
                source_dir = get_cado_source_dir()
                if source_dir is not None and (source_dir / cofact_path).is_file():
                    cofact_path = source_dir / cofact_path
            args_dict["file-cofact"] = str(cofact_path)
        return args_dict

    def compile_command_las(
        self,
        poly_file,
        fb_file,
        out_file,
        q0,
        q1,
        n_sample=None,
        t=None,
        memory_margin=55,
        with_dup_removal=False,
        path_hint_table=None,
        seed=None,
    ):

        args_dict = self.common_dict_las(
            poly_file,
            fb_file,
            out_file,
            q0,
            q1,
            n_sample=n_sample,
            t=t,
            memory_margin=memory_margin,
            seed=seed,
        )

        if with_dup_removal:
            args_dict.update(
                {
                    "dup": True,
                    "dup-qmin": f"0,{self.qmin}",
                }
            )

        if path_hint_table:
            args_dict.update({"hint-table": path_hint_table})

        return compile_command_from_dict(args_dict)

    def one_sided_config(self):
        """Inherit LAS settings without mutating the two-sided configuration."""
        data = {
            key: value
            for key, value in vars(self).items()
            if key != "onesided_overrides"
        }
        overrides = getattr(self, "onesided_overrides", {})
        # A and I describe the same area; an override must replace the old choice.
        if "I" in overrides:
            data.pop("A", None)
        if "A" in overrides:
            data.pop("I", None)
        data.update(overrides)
        data["lim0"] = 0
        required = (
            "lim1",
            "lpb0",
            "lpb1",
            "mfb0",
            "mfb1",
            "batchlpb0",
            "batchlpb1",
            "batchmfb0",
            "batchmfb1",
        )
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError("Missing one-sided parameters: " + ", ".join(missing))
        for key in required:
            value = data[key]
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or value <= 0
                or int(value) != value
            ):
                raise ValueError(
                    f"One-sided parameter {key} must be a positive integer"
                )
            data[key] = int(value)
        if not any(key in data for key in ("A", "I")):
            raise ValueError("Missing one-sided sieve area: A or I")
        return ConfigLas(data)

    def compile_command_precompbatch(self, poly_file, batchfiles, t):
        args = {"poly": poly_file, "lim0": 0, "lim1": self.lim1, "t": t}
        for side in (0, 1):
            args[f"batchfile{side}"] = batchfiles[side]
            args[f"batchlpb{side}"] = getattr(self, f"batchlpb{side}")
        return compile_command_from_dict(args)

    def compile_command_finishbatch(self, poly_file, batchfiles, input_file, t):
        args = {"poly": poly_file, "in": input_file, "t": t, "doecm": True}
        for side in (0, 1):
            for name in ("lim", "lpb", "mfb", "batchlpb", "batchmfb"):
                args[f"{name}{side}"] = getattr(self, f"{name}{side}")
            args[f"batchfile{side}"] = batchfiles[side]
        if hasattr(self, "ncurves0"):
            args["ncurves0"] = self.ncurves0
        return compile_command_from_dict(args)

    def compile_command_one_sided_las(
        self,
        poly_file,
        fb_file,
        cache_file,
        survivors,
        q0,
        q1,
        n_samples,
        memory_margin,
        batch_print_survivors_filesize,
        warmup=False,
    ):
        args = self.common_dict_las(
            poly_file, fb_file, "", q0, q1, memory_margin, n_sample=n_samples
        )
        args.pop("out")  # The coordinator captures stdout, including per-q stats.
        args.update(
            {"memory-margin": memory_margin, "fbc": cache_file, "production": True}
        )
        if hasattr(self, "seed"):
            args["seed"] = self.seed
        if warmup:
            args.pop("random-sample")
            args["nq"] = 0
        else:
            args["batch-print-survivors"] = survivors
            args["batch-print-survivors-filesize"] = batch_print_survivors_filesize
        return compile_command_from_dict(args)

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

    @classmethod
    def generate_output_files_las(cls, config, counter):
        q0 = config.cado_configs.config_las.qmin
        return [
            f"{config.path_forged_relations}_{i * q0}_{(i + 1) * q0}"
            for i in range(1, counter)
        ]


# A table of correspondence between the parameter anmes in the the config files of Cado and the actual arguments required by the cado binaries
LUT_ARGUMENTS_POLYSELECT = {
    "nrkeep": "keep",
    "threads": "t",
}


def clean_polyselect_config(config_dict):
    logging.getLogger(__name__).debug("CADO configuration: %s", config_dict)

    new_elements = {}
    keys_to_remove = ["adrange", "wutimeout"]
    for key, value in config_dict.items():
        if key in LUT_ARGUMENTS_POLYSELECT:
            new_elements[LUT_ARGUMENTS_POLYSELECT[key]] = value
            keys_to_remove.append(key)
    for key in keys_to_remove:
        config_dict.pop(key, None)
    config_dict.update(new_elements)

    # add admin = 0 (seems to be default practice)
    config_dict.setdefault("admin", 0)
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
        key = key.split(".")[-1].replace("-", "_")
        las[key] = value
    for key, value in params["filter"].items():
        key = key.split(".")[-1]
        filter[key] = value
    for side in ("lpb0", "lpb1"):
        if side in filter and side in las and filter[side] != las[side]:
            logging.getLogger(__name__).warning(
                "Filter %s=%s differs from LAS %s=%s; fake_rels uses LAS %s",
                side,
                filter[side],
                side,
                las[side],
                side,
            )
    for key, value in params["linalg"].items():
        key = key.split(".")[-1]
        linalg[key] = value

    config_las = ConfigLas(las)
    config_las.onesided_overrides = {
        key.removeprefix("tasks.sieve.onesided."): value
        for key, value in params["las_onesided"].items()
    }
    return ConfigsHolder(
        ConfigPolySelect(polyselect),
        ConfigRopt(ropt),
        config_las,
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
        self,
        poly_file,
        sample_file,
        t,
        shrink_factor,
        qmin,
        qmax,
        sample_path_exact=None,
        seed=None,
    ):
        if sample_path_exact is not None:
            sample_arg = str(sample_path_exact)
        else:
            sample_arg = f"{sample_file}_{qmin}_{qmax}"
        fake_rels = {
            "poly": poly_file,
            "lpb0": self.config_las.lpb0,
            "lpb1": self.config_las.lpb1,
            "q0": qmin,
            "q1": qmax,
            "sqside": getattr(self.config_las, "sqside", 1),
            "allow-compsq": False,
            "sample": sample_arg,
            "shrink-factor": shrink_factor,
            "seed": seed,
            "t": t,
            "virtual": True,
        }
        return compile_command_from_dict(fake_rels)


class ConfigFilter(Config):
    def compile_purge_command(self, path_purged_file, path_relations, t, keep=None):
        purge = {
            "out": path_purged_file,
            "keep": self.keep if keep is None else int(keep),
            "t": t,
        }
        if isinstance(path_relations, (list, tuple)):
            rels = [str(p) for p in path_relations]
        else:
            rels = [path_relations]
        return compile_command_from_dict(purge) + rels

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
            5
            * (
                2 * 2 ** int(self.lpb0) / log(2 ** int(self.lpb0))
                + 2 * 2 ** int(self.lpb1) / log(2 ** int(self.lpb1))
            )
            / shrink_factor
        )

    def compile_replay_command(
        self,
        path_purged_file,
        path_merged_file,
        path_out_bin_file,
        path_index_file=None,
        skip=None,
    ):
        replay = {
            "purged": path_purged_file,
            "his": path_merged_file,
            "out": path_out_bin_file,
            "index": path_index_file,
            "skip": skip,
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
            "ys": f"0..{self.n}",
            "start": 0,
            "interval": 2,
            "end": 2,
            "thr": "1x1",  # we bench only one chunk
            "seed": 1,
            # "full_report": 1,
            "balancing_options": "reorder=columns",
            "wdir": path_wdir,
            # "save_submatrices":True
        }
        return compile_command_from_dict(krylov)

    def compile_random_matrix_command(self, nrows, ncols, density, path_random_matrix):
        args = {
            "nrows": nrows,
            "ncols": ncols,
            "d": round(density),
            "o": path_random_matrix,
            "-binary": True,
        }
        return compile_command_from_dict(args)

    def compile_mfscan2_command(self, path_random_matrix):
        args = {
            "mfile": path_random_matrix,
        }
        return compile_command_from_dict(args)

    def compile_bwc_pl_command(self, grid_thread, path_matrix, workdir):
        args = {
            "thr": grid_thread,
            "m": self.m,
            "n": self.n,
            "prime": 2,
            "nullspace": "left",
            "matrix": path_matrix,
            "wdir": workdir,
            "balancing_options": "reorder=columns",
            # "save_submatrices":1
        }
        return compile_command_from_dict_for_perl(args)
