import json
import pathlib
import re

import pandas as pd

_RE_KV = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=\s*(.*?)\s*$")
_RE_INT = re.compile(r"^[+-]?\d+$")
_RE_FLOAT = re.compile(r"^[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?$")


def _coerce_value(value: str):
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


def _parse_polyselect_params_from_path(path: str):
    """
    Return a dict of all tasks.polyselect.* parameters found in the file.
    Keys are full parameter names (e.g. 'tasks.polyselect.degree').
    Values are raw strings (unquoted, comments stripped).
    Later occurrences override earlier ones.
    """
    params = {"polyselect": {}, "las": {}, "filter": {}, "linalg": {}}

    with open(path, "r", encoding="utf-8", errors="replace") as f:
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

            key, val = m.group(1), _coerce_value((m.group(2)))
            if key.startswith("tasks.polyselect."):
                params["polyselect"][key] = val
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
            ]:
                params["las"][key] = val
            elif key.startswith("tasks") and key in [
                "tasks.lpb0",
                "tasks.lpb1",
            ]:
                params["las"][key] = val
                params["filter"][key] = val
    return params


def _parse_polyselect_parameters(num_digits: int):
    path_parameters_file = f"{pathlib.Path(__file__).parent.resolve()}/../inria_kleptomaniak_cado_nfs/parameters/factor/params.c{num_digits}"

    return _parse_polyselect_params_from_path(path_parameters_file)


def _create_config_from_parameters(
    name_experiment, num_digits, num_threads=100, override_degree=None
):
    params = _parse_polyselect_parameters(num_digits)

    config = {
        "polyselect": {},
        "polyselect_ropt": {},
    }

    config["polyselect"]["required"] = {
        name: params[f"tasks.polyselect.{name}"] for name in ["degree", "P"]
    }

    if override_degree:
        config["polyselect"]["required"]["degree"] = override_degree

    # No N as it is sampled at random
    config["polyselect"]["required"]["N"] = None

    config["polyselect"]["extra"] = {
        name: params[f"tasks.polyselect.{name}"] for name in ["admax", "nq"]
    }
    assert config["polyselect"]["extra"]["admax"] is not None
    config["polyselect"]["extra"]["incr"] = (
        int(float(config["polyselect"]["extra"]["admax"])) // 50
    )
    config["polyselect"]["extra"]["keep"] = 8
    config["polyselect"]["extra"]["t"] = num_threads

    config["polyselect_ropt"]["required"] = {"inputpolys": None}
    config["polyselect_ropt"]["extra"] = {"t": num_threads}

    with open(
        pathlib.Path(__file__).parent.resolve()
        / f"configs/config_{name_experiment}/degree_{config['polyselect']['required']['degree']}/{num_digits}_digits/config.json",
        "w",
    ) as f:
        json.dump(config, f, indent="\t\t")


def retrieve_all_parameters_from_cado():
    pattern = re.compile(r"params\.c(\d+)")

    folder = pathlib.Path(
        f"{pathlib.Path(__file__).parent.resolve()}/../../cado-nfs/parameters/factor"
    )

    for p in folder.iterdir():
        m = pattern.search(p.name)
        if m:
            num_digits = int(m.group(1))
            for d in [4, 5, 6]:
                _create_config_from_parameters(
                    "with_parameters_cado_NFS",
                    num_digits,
                    override_degree=d,
                )


def export_all_parameters_to_csv():
    pattern = re.compile(r"params\.c(\d+)")

    folder = pathlib.Path(
        f"{pathlib.Path(__file__).parent.resolve()}/../inria_kleptomaniak_cado_nfs/parameters/factor"
    )

    rows = []
    for p in folder.iterdir():
        m = pattern.search(p.name)
        if m:
            num_digits = int(m.group(1))
            params = _parse_polyselect_parameters(num_digits)
            degree_cado = params["tasks.polyselect.degree"]
            P = params["tasks.polyselect.P"]
            admax = params["tasks.polyselect.admax"]
            nq = params["tasks.polyselect.nq"]

            rows.append([num_digits, degree_cado, P, admax, nq])

    df = pd.DataFrame(rows, columns=["num_digits", "degree_cado", "P", "admax", "nq"])

    df.to_csv("data/experiment_with_parameters_cado_NFS/parameters.csv")
