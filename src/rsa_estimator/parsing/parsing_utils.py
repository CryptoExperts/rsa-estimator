import re

# RE used for both sopt and ropt

RE_DEGREE = re.compile(r"(?:^|\s)-degree\s+(?P<deg>-?\d+)(?:\s|$)")
RE_CMD = re.compile(r"^#\s+\([0-9a-f+]+\)\s+(?P<cmd>.+)$")


def parse_degree_from_cmd(cmdline: str) -> int:
    m = RE_DEGREE.search(cmdline)
    if not m:
        raise ValueError(f"Unable to parse degree in  file {__file__}")
    return int(m.group("deg"))


def parse_score(text: str) -> dict:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError("Expected at least two non-empty lines")

    score_line, murphy_line = lines[-2:]

    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"

    new_format = re.search(
        rf"exp_E\s+({number}),\s*"
        rf"lognorm\s+({number}),\s*"
        rf"alpha\s+({number})\s*"
        rf"\(proj\s+({number})\),\s*"
        rf"skew\s+({number}),\s*"
        r"(\d+)\s+rroots",
        score_line,
    )

    if new_format:
        stats = {
            "E": float(new_format.group(1)),
            "lognorm": float(new_format.group(2)),
            "alpha": float(new_format.group(3)),
            "proj_alpha": float(new_format.group(4)),
            "real_roots": int(new_format.group(6)),
        }
    else:
        raise ValueError(f"Unable to parse score line: {score_line!r}")

    murphy = re.search(
        rf"MurphyE\(Bf=({number}),\s*(?:Bg|Bf)=({number}),\s*"
        rf"area=({number})\)\s*=\s*({number})",
        murphy_line,
    )
    if not murphy:
        raise ValueError(f"Unable to parse MurphyE line: {murphy_line!r}")

    stats.update(
        {
            "MurphyE": float(murphy.group(4)),
            "murphy_parameters": {
                "Bf": float(murphy.group(1)),
                "Bg": float(murphy.group(2)),
                "area": float(murphy.group(3)),
            },
        }
    )
    return stats
