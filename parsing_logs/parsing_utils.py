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
