import csv
import re
from typing import Dict, Optional

# RE used for both sopt and ropt

RE_DEGREE = re.compile(r"(?:^|\s)-degree\s+(?P<deg>-?\d+)(?:\s|$)")
RE_CMD = re.compile(r"^#\s+\([0-9a-f+]+\)\s+(?P<cmd>.+)$")


def parse_degree_from_cmd(cmdline: str) -> int:
    m = RE_DEGREE.search(cmdline)
    if not m:
        raise ValueError(f"Unable to parse degree in  file {__file__}")
    return int(m.group("deg"))


# Example of input:
# # side 1 lognorm 44.00, E 42.47, alpha -1.53 (proj -1.68), 6 real roots
# # side 1 MurphyE(Bf=1e+07,Bg=5e+06,area=1e+16) = 2.3971e-13
def parse_score(text: str):
    pattern_row_1 = (
        r"lognorm\s+([+-]?\d+(?:\.\d+)?),\s*"
        r"E\s+([+-]?\d+(?:\.\d+)?),\s*"
        r"alpha\s+([+-]?\d+(?:\.\d+)?)\s*"
        r"\(proj\s+([+-]?\d+(?:\.\d+)?)\),\s*"
        r"(\d+)\s+real roots"
    )

    pattern_row_2 = (
        r"MurphyE\(Bf=([^\s,]+),Bg=([^\s,]+),area=([^\s,)]+)\)\s*=\s*([^\s]+)"
    )

    stats = {}

    m1 = re.search(pattern_row_1, text)
    if m1:
        stats.update(
            {
                "lognorm": float(m1.group(1)),
                "E": float(m1.group(2)),
                "alpha": float(m1.group(3)),
                "proj_alpha": float(m1.group(4)),
                "real_roots": int(m1.group(5)),
            }
        )
    else:
        raise ValueError("Ill-formed score text. Unable to parse first row")

    m2 = re.search(pattern_row_2, text)
    if m2:
        stats.update(
            {
                "MurphyE": float(m2.group(4)),
                "murphy_parameters": {
                    "Bf": float(m2.group(1)),
                    "Bg": float(m2.group(2)),
                    "area": float(m2.group(3)),
                },
            }
        )
    else:
        raise ValueError("Ill-formed score text. Unable to parse second row")
    return stats
