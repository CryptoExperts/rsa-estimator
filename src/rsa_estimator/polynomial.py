import pathlib
import tempfile
from decimal import Decimal, localcontext
from math import pi, sqrt

import numpy as np

from .cado.commands import alpha, score
from .parsing.parse_polynomial import parse_polynomial
from .parsing.parsing_utils import parse_score
from .polynomial_generation.resultant import linear_resultant_in_Z

# Exact L2 integral weights from cado-nfs polyselect/polyselect_norms.cpp (L2_DMAX = 16)
COEFFS_INTEGRAL = {
    0: [1],
    1: [2],
    2: [1, 6],
    3: [4, 20],
    4: [3, 10, 70],
    5: [12, 28, 252],
    6: [10, 28, 84, 924],
    7: [40, 72, 264, 3432],
    8: [35, 90, 198, 858, 12870],
    9: [140, 220, 572, 2860, 48620],
    10: [126, 308, 572, 1716, 9724, 184756],
    11: [504, 728, 1560, 5304, 33592, 705432],
    12: [462, 1092, 1820, 4420, 16796, 117572, 2704156],
}


def compute_l2_lognorm(coeffs, skew: float) -> float:
    """Exact port of L2_lognorm from cado-nfs polyselect/polyselect_norms.cpp."""
    d = len(coeffs) - 1
    with localcontext() as ctx:
        ctx.prec = 80
        a = [Decimal(int(c)) for c in coeffs]
        s = Decimal(str(float(skew)))
        invs = Decimal(1) / s
        s2, is2 = s * s, invs * invs
        tt = Decimal(0)
        u0 = invs if (d & 1) else Decimal(1)
        u1 = s if (d & 1) else Decimal(1)
        p0, p1 = d // 2, d - d // 2
        weights = COEFFS_INTEGRAL[d]
        for k in range(d // 2 + 1):
            t0 = sum(
                (a[p0 - k - i] * a[p0 - k + i] for i in range(1, d // 2 - k + 1)),
                Decimal(0),
            )
            t1 = sum(
                (a[p1 + k - i] * a[p1 + k + i] for i in range(1, d // 2 - k + 1)),
                Decimal(0),
            )
            t0 = (2 * t0 + a[p0 - k] * a[p0 - k]) * u0
            t1 = (2 * t1 + a[p1 + k] * a[p1 + k]) * u1
            u0 *= is2
            u1 *= s2
            tt += Decimal(weights[k]) * (t0 + t1)
        val = tt * Decimal(str(pi)) / Decimal(d + 1) / Decimal(1 << (2 * d))
        return float(val.ln() / Decimal(2))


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
                f"{('+' if ci > 0 else '-') if i != len(self.f) - 1 else ('-' if ci < 0 else '')}{abs(ci)}*x^{i}"
                for i, ci in reversed(list(enumerate(self.f)))
            ]
        )
        string += "\n"
        string += (
            f"# g(x) = {self.g[1]}*x{'+' if self.g[0] >= 0 else '-'}{abs(self.g[0])}"
        )
        string += "\n"
        return string

    def export_to_file(self, filename, header=""):
        path = pathlib.Path(filename)
        with open(path, "w") as f:
            f.write(f"## {header} ##\n")
            f.write(self.to_string())

    def compute_score(self):
        with tempfile.TemporaryDirectory(prefix="rsa-estimator-score-") as directory:
            path = pathlib.Path(directory) / "input.poly"
            self.export_to_file(path)
            raw_output = score(path, echo_cmd=False)
            raw_alpha = alpha(path, echo_cmd=False) if "alpha" not in raw_output else None
        self.stats = PolyStats(**parse_score(raw_output, alpha_text=raw_alpha))
        self.stats.real_roots_value = self.compute_real_roots()

    def compute_lognorm(self):
        return compute_l2_lognorm(self.f, self.skew)

    def compute_resultant(self):
        return linear_resultant_in_Z(
            self.f,
            self.g[0],
            self.g[1],
        )

    def compute_real_roots(self):
        roots = np.roots([float(c) for c in self.f[::-1]])
        # Keep only real roots (tolerance for numerical error)
        return sorted([float(r.real) for r in roots if abs(r.imag) < 1e-10])

    def recompute_best_skewness(self):
        skewness_poly_derivative = self.L2_skewness_derivative_numerator()
        roots = np.roots(skewness_poly_derivative[::-1])
        # filter only the positive roots
        roots = [float(r.real) for r in roots if abs(r.imag) < 1e-8 and r.real > 0]
        if not roots:
            return self.skew
        best_s = sqrt(roots[0])
        best_l = compute_l2_lognorm(self.f, best_s)
        for root in roots[1:]:
            s = sqrt(root)
            cur_l = compute_l2_lognorm(self.f, s)
            if cur_l < best_l:
                best_l = cur_l
                best_s = s
        self.skew = best_s
        return best_s

    def L2_skewness_derivative_numerator(self):
        # directly transposed from the cado function) cf polyselect_norms.c l217
        a = [float(c) for c in self.f]
        d = self.degree
        dP = [0.0] * (d + 1)

        for k in range(d + 1):
            t0 = 0.0
            for i in range(1, min(k, d - k) + 1):
                t0 += a[k - i] * a[k + i]
            t0 = 2.0 * t0 + a[k] * a[k]
            j = (abs(d - 2 * k) - (d & 1)) // 2
            t0 = t0 * COEFFS_INTEGRAL[d][j] * (2 * k - d)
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
        self.real_roots_value = []
        self.E = E
        self.MurphyE = MurphyE
        mp = default_murphy_parameters() if murphy_parameters is None else murphy_parameters
        self.Bf = mp["Bf"]
        self.Bg = mp["Bg"]
        self.area = mp["area"]

    def to_string(self):
        return f"""# side 1 lognorm {self.lognorm}, E {self.E}, alpha {self.alpha} (proj_alpha {self.proj_alpha}), {self.real_roots} real roots\n# side 1 MurphyE(Bf={self.Bf},Bg={self.Bg},area={self.area})={self.MurphyE}\n# actual roots = {self.real_roots_value}\n"""
