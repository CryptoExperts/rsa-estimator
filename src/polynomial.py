import json
import pathlib
import subprocess
from math import sqrt

import numpy as np

from bin_wrappers import score
from parsing_logs.parse_polynomial import parse_polynomial
from parsing_logs.parsing_utils import parse_score


def call_sage(function_name: str, *args):
    path_sage = pathlib.Path("/home/nicolas/miniforge3/envs/sage/bin/sage")

    path_sage_bridge = (
        pathlib.Path(__file__).parent / "polynomial_generation/sage_bridge.py"
    ).resolve()

    payload = {
        "function": function_name,
        "args": args,
    }
    try:
        result = subprocess.run(
            [
                path_sage,
                "-python",
                str(path_sage_bridge),
                json.dumps(payload),
            ],
            check=True,
            capture_output=True,
            text=True,
            cwd=str(pathlib.Path(__file__).parent / "../"),
        )

        if function_name == "resultant_wrapper":
            return json.loads(result.stdout)["resultant"]
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Sage call failed\n"
            f"Command: {e.cmd}\n"
            f"Return code: {e.returncode}\n"
            f"STDOUT:\n{e.stdout}\n"
            f"STDERR:\n{e.stderr}"
        ) from e


class PolynomialPair:
    def __init__(self, n, f, g, skew, stats=None):
        self.n = n
        self.g = g
        self.f = f
        self.degree = len(f) - 1
        self.skew = skew
        self.stats = stats

    def copy(self):
        return PolynomialPair(self.n, self.f, self.g, self.skew)

    def to_string(self):
        string = f"""n: {self.n}\n
Y0: {self.g[0]}
Y1: {self.g[1]}\n"""
        for i in range(self.degree + 1):
            string += f"c{i}: {self.f[i]}\n"
        string += f"skew: {self.skew}\n"
        if self.stats is not None:
            string += self.stats.to_string()
        # Print a commented formatted version  for the `parse_poly` parser
        string += "# f(x) = "
        string += "".join(
            [
                f"{('+' if ci > 0 else '-') if i != len(self.f) - 1 else ''}{abs(ci)}*x^{i}"
                for i, ci in reversed(list(enumerate(self.f)))
            ]
        )
        string += "\n"
        string += (
            f"# g(x) = {self.g[1]}*x{'+' if self.g[0] > 0 else '-'}{abs(self.g[0])}"
        )
        string += "\n"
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
        self.stats.real_roots_value = self.compute_real_roots()

    def compute_resultant(self):
        return call_sage(
            "resultant_wrapper",
            [self.f, self.g[0], self.g[1]],
        )

    def compute_real_roots(self):
        roots = np.roots(self.f[::-1])
        # Keep only real roots (tolerance for numerical error)
        return sorted([r.real for r in roots if abs(r.imag) < 1e-10])

    def recompute_best_skewness(self):
        skewness_poly_derivative = self.L2_skewness_derivative_numerator()
        roots = np.roots(skewness_poly_derivative)
        # filter only the positive roots
        roots = [r for r in roots if r > 0]
        best_s = sqrt(roots[0])
        if len(roots) > 1:
            current = self.copy()
            current.compute_score()
            best_l = current.stats.lognorm
            for root in roots[1:]:
                s = sqrt(root)
                current = self.copy()
                current.skew = s
                current.compute_score()
                l = current.stats.lognorm
                if l < best_l:
                    best_l = l
                    best_s = s
        self.skew = best_s

    def L2_skewness_derivative_numerator(self):
        # directly transposed from the cado function) cf polyselect_norms.c l217

        coeffs_integral = {
            4: [3, 10, 70],
            5: [12, 28, 252],
            6: [10, 28, 84, 924],
        }

        a = self.f
        d = self.degree
        dP = [0.0] * (d + 1)

        for k in range(d + 1):
            t0 = 0.0
            for i in range(1, min(k, d - k) + 1):
                t0 += a[k - i] * a[k + i]
            t0 = 2.0 * t0 + a[k] * a[k]
            j = (abs(d - 2 * k) - (d & 1)) // 2
            t0 = t0 * coeffs_integral[d][j] * (2 * k - d)
            dP[k] = t0

        while len(dP) > 1 and dP[-1] == 0:
            dP.pop()

        return dP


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
        return f"""# side 1 lognorm {self.lognorm}, E {self.E}, alpha {self.alpha} (proj_alpha {self.proj_alpha}), {self.real_roots} real roots\n# side 1 MurphyE(Bf={self.Bf},Bg={self.Bg},area={self.area})={self.MurphyE}\n# actual roots = {self.real_roots_value}\n"""
