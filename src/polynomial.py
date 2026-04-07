import pathlib
import re

from bin_wrappers import score
from parsing_logs.parse_polynomial import parse_polynomial
from parsing_logs.parsing_utils import parse_score


class PolynomialPair:
    def __init__(self, n, f, g, skew, stats=None):
        self.n = n
        self.g = g
        self.f = f
        self.degree = len(f) - 1
        self.skew = skew
        self.stats = stats

    def to_string(self):
        string = f"""n: {self.n}\n
        Y0: {self.g[0]}
        Y1: {self.g[1]}\n"""
        for i in range(self.degree + 1):
            string += f"c{i}: {self.f[i]}\n"
        string += f"skew: {self.skew}\n"
        if self.stats is not None:
            string += self.stats.to_string()
        return string

    def export_to_file(self, filename, header=""):
        path = pathlib.Path(filename)
        with open(path, "w") as f:
            f.write(f"## {header} ##\n")
            f.write(self.to_string())

    def compute_score(self):
        # write in a file
        self.export_to_file("/tmp/poly_for_scoring.poly")
        score("/tmp/poly_for_scoring.poly")
        # run the cado score binary
        raw_output = score("/tmp/poly_for_scoring.poly")
        self.stats = PolyStats(**parse_score(raw_output))


def import_from_cado_file(filename):
    path = pathlib.Path(filename)
    with open(path, "r") as f:
        lines = f.readlines()

    poly = parse_polynomial(lines)
    return PolynomialPair(poly["n"], poly["f"], poly["g"], poly["skew"])


def default_murphy_parameters():
    return {"Bf": 1e7, "Bg": 5e6, "area": 1e16}


class PolyStats:
    def __init__(
        self, lognorm, alpha, proj_alpha, E, real_roots, MurphyE, murphy_parameters=None
    ):
        self.lognorm = lognorm
        self.alpha = alpha
        self.proj_alpha = proj_alpha
        self.real_roots = real_roots
        self.E = E
        self.MurphyE = MurphyE
        if murphy_parameters is None:
            self.Bf, self.Bg, self.area = default_murphy_parameters()
        else:
            self.Bf = murphy_parameters["Bf"]
            self.Bg = murphy_parameters["Bf"]
            self.area = murphy_parameters["area"]

    def to_string(self):
        return f"""# side 1 lognorm {self.lognorm}, E {self.E}, alpha {self.alpha} (proj_alpha {self.proj_alpha}), {self.real_roots}\n# side 1 MurphyE(Bf={self.Bf},Bg={self.Bg},area={self.area})={self.MurphyE}\n"""
