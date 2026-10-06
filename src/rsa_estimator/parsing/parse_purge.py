import re


class NegativeExcess(Exception):
    pass


def parse_excess_purge(path):
    RE_RESULTS = re.compile(r"nrows=([1-9]\d*) ncols=([1-9]\d*) excess=([+-]?\d+)")

    with open(path, "r") as f:
        text = f.read()

    m = RE_RESULTS.search(text)
    if m is not None:
        return {
            "nrows": int(m.group(1)),
            "ncols": int(m.group(2)),
            "excess": int(m.group(3)),
        }
    else:
        raise ValueError(f"Impossible to parse the files in {path}")
