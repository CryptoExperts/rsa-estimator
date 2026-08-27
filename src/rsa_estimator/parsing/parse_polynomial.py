import re
import logging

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

    return [coeffs.get(i, 0) for i in range(max_deg + 1)]


def parse_polynomial(lines):
    if isinstance(lines, str):
        lines = lines.splitlines()

    n = None
    skew = None
    f = None
    g = None

    for line in lines:
        line = line.strip()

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

        if f is None:
            m = re.match(r"^#\s*f\(x\)\s*=\s*(.+)$", line)
            if m:
                f = _parse_poly(m.group(1))
                continue

        if g is None:
            m = re.match(r"^#\s*g\(x\)\s*=\s*(.+)$", line)
            if m:
                g = _parse_poly(m.group(1))
                continue

    if n is None or skew is None or f is None or g is None:
        LOGGER.critical(f"There's a problem here: n={n}, f={f}, g={g}, skew={skew}")
        raise ValueError("Missing required fields")

    return {
        "n": n,
        "skew": skew,
        "f": f,
        "g": g,
    }
