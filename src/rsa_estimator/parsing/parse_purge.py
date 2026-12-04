import re


class NegativeExcess(Exception):
    pass


def parse_excess_purge(path):
    RE_RESULTS = re.compile(r"nrows=(\d+)\s+ncols=(\d+)\s+excess=([+-]?\d+)")

    with open(path, "r") as f:
        text = f.read()

    matches = list(RE_RESULTS.finditer(text))
    if matches:
        m = matches[-1]
        return {
            "nrows": int(m.group(1)),
            "ncols": int(m.group(2)),
            "excess": int(m.group(3)),
        }
    else:
        raise ValueError(f"Impossible to parse the files in {path}")
