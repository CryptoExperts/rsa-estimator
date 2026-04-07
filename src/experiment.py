import os
import pathlib

# An experiment calling successively the two binaries `polyselect` and `polyselect_ropt`, logging the two outputs
from dataclasses import dataclass, field
from pathlib import Path
from random import sample

from bin_wrappers import polyselect, polyselect_ropt
from config import load_config_polyselect_from_rsa_estimator
from Crypto.Util.number import getPrime
from parsing_logs.parse_polyselect import (
    parse_log_polyselect,
    reexport_logs,
    write_csv_polyselect,
)
from parsing_logs.parse_ropt import parse_log_ropt, write_csv_ropt


@dataclass
class Experiment:
    name: str
    suffixes: list[str]
    N: None
    root: Path = field(default_factory=lambda: Path.cwd())

    def concatenate_suffixes(self) -> str:
        return "/".join(self.suffixes)

    def config_filename(self) -> str:
        base = self.root / "configs" / f"config_{self.name}"
        if (base / "common.json").exists():
            return str(base / "common.json")
        cur = base
        for suffix in self.suffixes:
            cur = cur / suffix
            if (cur / "common.json").exists():
                return str(cur / "common.json")
        return str(cur / "config.json")

    def output_log_filename(self, kind: str) -> str:
        return str(
            self.root
            / "data"
            / f"experiment_{self.name}"
            / Path(*self.suffixes)
            / f"{kind}.log"
        )

    def export_log_to_csv(self, kind):
        in_file = self.output_log_filename(kind)
        out_file = in_file + ".csv"

        if kind == "polyselect":
            degree_arg, records = parse_log_polyselect(in_file)
            write_csv_polyselect(out_file, degree_arg, records)
        elif kind == "polyselect_ropt":
            degree_arg, records = parse_log_ropt(in_file)
            write_csv_ropt(out_file, degree_arg, records)
        else:
            raise ValueError("Not the good kind for parsing")

    def run_polyselect(self):
        config, _ = load_config_polyselect_from_rsa_estimator(self.config_filename())
        assert config is not None
        print(f"N = {config.N}")
        if config.N is None:
            assert self.N, (
                "N is not specified in the config file, nor in the Experiment object"
            )
            config.__setattr__("N", self.N)

        logs_polyselect = polyselect(config.compile_cmd())

        path = pathlib.Path(self.output_log_filename("polyselect"))
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(self.output_log_filename("polyselect"), "w") as f:
            f.write(logs_polyselect)

    def run_polyselect_ropt(self):
        _, config = load_config_polyselect_from_rsa_estimator(self.config_filename())
        assert config is not None
        if config.inputpolys is None:
            config.inputpolys = self.output_log_filename(
                "polyselect"
            )  # output of `polyselect`` is the input of `polyselect_ropt`

        logs_polyselect_ropt = polyselect_ropt(config.compile_cmd())

        with open(self.output_log_filename("polyselect_ropt"), "w") as f:
            f.write(logs_polyselect_ropt)

    def run_all(self):
        self.run_polyselect()
        self.run_polyselect_ropt()

        # Parsing
        self.export_log_to_csv("polyselect")
        self.export_log_to_csv("polyselect_ropt")

    def reduce_output_polyselect(self, num_records: int):
        # parse the output of polyselect and only keeps `num_records` polynomials. Then rewrite the file
        log_file = self.output_log_filename("polyselect")
        _, records = parse_log_polyselect(log_file)
        if len(records) <= num_records:
            return
        # rename the old file
        os.rename(
            self.output_log_filename("polyselect"),
            self.output_log_filename("polyselect") + ".original",
        )
        # choose records to keep at random
        records_kept = dict(sample(list(records.items()), k=num_records))
        reexport_logs(records_kept, self.output_log_filename("polyselect"))

    def run_reduced_version(self, num_records: int):
        self.run_polyselect()
        self.reduce_output_polyselect(num_records)
        self.run_polyselect_ropt()

        # Parsing
        self.export_log_to_csv("polyselect")
        self.export_log_to_csv("polyselect_ropt")


def create_random_rsa_modulus(bitsize_N):
    p = getPrime(bitsize_N // 2)
    q = getPrime(bitsize_N // 2)
    return p * q


def create_experiment_random_N(
    name: str, suffixes: list[str], bitsize_N: int
) -> Experiment:
    N = create_random_rsa_modulus(bitsize_N)
    return Experiment(name, suffixes, N)
