import re

_RE_KV = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*[:=]\s*(.*?)\s*$")
_RE_QUOTED_STRING = re.compile(r'^"((?:[^"\\]|\\.)*)"$')
_RE_INT = re.compile(r"^[+-]?\d+$")
_RE_FLOAT = re.compile(r"^[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?$")


def _coerce_value(value: str):
    match = _RE_QUOTED_STRING.fullmatch(value)
    if match:
        return bytes(match.group(1), "utf-8").decode("unicode_escape")

    if _RE_INT.fullmatch(value):
        return int(value)
    if _RE_FLOAT.fullmatch(value):
        return float(value)
    return value


def _strip_inline_comment(s: str) -> str:
    # Comments start at the first '#' that is not inside double quotes.
    out = []
    in_quotes = False
    i = 0
    while i < len(s):
        c = s[i]
        if c == '"':
            in_quotes = not in_quotes
            out.append(c)
            i += 1
            continue
        if c == "#" and not in_quotes:
            break
        out.append(c)
        i += 1
    return "".join(out).strip()


def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return v[1:-1]
    return v


def parse_polyselect_params_from_path(path: str):
    """
    Return a dict of all tasks.polyselect.* parameters found in the file.
    Keys are full parameter names (e.g. 'tasks.polyselect.degree').
    Values are raw strings (unquoted, comments stripped).
    Later occurrences override earlier ones.
    """
    params = {
        "polyselect": {},
        "las": {},
        "filter": {},
        "linalg": {},
        "las_onesided": {},
    }

    with open(path, "r") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            line = _strip_inline_comment(raw_line)
            if not line:
                continue

            m = _RE_KV.match(line)
            if not m:
                continue

            key, val = m.group(1), _coerce_value(m.group(2))
            if key.startswith("tasks.polyselect."):
                params["polyselect"][key] = val
            elif key.startswith("tasks.sieve.onesided."):
                params["las_onesided"][key] = val
            elif key.startswith("tasks.sieve"):
                params["las"][key] = val
            elif key.startswith("tasks.filter"):
                params["filter"][key] = val
            elif key.startswith("tasks.linalg"):
                params["linalg"][key] = val
            elif key.startswith("tasks") and key in [
                "tasks.I",
                "tasks.qmin",
                "tasks.A",
                "tasks.lim0",
                "tasks.lim1",
                "tasks.sublat",
                "tasks.bkthresh1",
                "tasks.bkthresh2",
                "tasks.bkmult",
                "tasks.file-cofact",
                "tasks.rels_wanted",
            ]:
                params["las"][key] = val
            elif key.startswith("tasks") and key in [
                "tasks.lpb0",
                "tasks.lpb1",
            ]:
                params["las"][key] = val
                params["filter"][key] = val
    return params
