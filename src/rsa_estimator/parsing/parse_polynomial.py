import logging
import re

LOGGER = logging.getLogger(__name__)


def _parse_poly(expr: str):
    expr = expr.replace("-", "+-")
    terms = [t.strip() for t in expr.split("+") if t.strip()]

    coeffs = {}

    for term in terms:
        if "x^" in term:
            c, d = term.split("x^")
            deg = int(d)
        elif "x" in term:
            c = term.replace("x", "")
            deg = 1
        else:
            c = term
            deg = 0

        c = c.replace("*", "").strip()

        if c in ("", "+"):
            coef = 1
        elif c == "-":
            coef = -1
        else:
            coef = int(c)

        coeffs[deg] = coeffs.get(deg, 0) + coef

    max_deg = max(coeffs)
    return [coeffs.get(i, 0) for i in range(max_deg + 1)]


def parse_polynomial(lines):
    if isinstance(lines, str):
        lines = lines.splitlines()

    n = None
    skew = None
    f_kv = {}
    g_kv = {}
    f_comment = None
    g_comment = None

    for line in lines:
        line = line.strip()
        if not line:
            continue

        if n is None:
            m = re.match(r"^n:\s*(-?\d+)$", line)
            if m:
                n = int(m.group(1))
                continue

        if skew is None:
            m = re.match(r"^skew:\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)$", line)
            if m:
                skew = float(m.group(1))
                continue

        m = re.match(r"^c(\d+):\s*(-?\d+)$", line)
        if m:
            f_kv[int(m.group(1))] = int(m.group(2))
            continue

        m = re.match(r"^Y(\d+):\s*(-?\d+)$", line)
        if m:
            g_kv[int(m.group(1))] = int(m.group(2))
            continue

        if f_comment is None:
            m = re.match(r"^#\s*f\(x\)\s*=\s*(.+)$", line)
            if m:
                f_comment = _parse_poly(m.group(1))
                continue

        if g_comment is None:
            m = re.match(r"^#\s*g\(x\)\s*=\s*(.+)$", line)
            if m:
                g_comment = _parse_poly(m.group(1))
                continue

    f = [f_kv.get(i, 0) for i in range(max(f_kv) + 1)] if f_kv else f_comment
    g = [g_kv.get(i, 0) for i in range(max(g_kv) + 1)] if g_kv else g_comment

    if n is None or skew is None or f is None or g is None:
        LOGGER.error(f"There's a problem here: n={n}, f={f}, g={g}, skew={skew}")
        raise ValueError("Missing required fields")

    return {
        "n": n,
        "skew": skew,
        "f": f,
        "g": g,
    }
