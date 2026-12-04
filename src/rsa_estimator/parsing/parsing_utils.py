import re

# RE used for both sopt and ropt

RE_DEGREE = re.compile(r"(?:^|\s)-degree\s+(?P<deg>-?\d+)(?:\s|$)")
RE_CMD = re.compile(r"^#\s+\([0-9a-f+]+\)\s+(?P<cmd>.+)$")


def parse_degree_from_cmd(cmdline: str) -> int:
    m = RE_DEGREE.search(cmdline)
    if not m:
        raise ValueError(f"Unable to parse degree in  file {__file__}")
    return int(m.group("deg"))


def parse_score(text: str, alpha_text: str | None = None) -> dict:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError("Expected at least two non-empty lines")

    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"

    new_format = re.search(
        rf"exp_E\s+({number}),\s*"
        rf"lognorm\s+({number}),\s*"
        rf"alpha\s+({number}),?\s*"
        rf"\(proj\s+({number})\),?\s*"
        rf"skew\s+({number}),\s*"
        r"(\d+)\s+rroots",
        text,
    )
    upstream_format = re.search(
        rf"exp_E\s+({number}),\s*"
        rf"lognorm\s+({number}),\s*"
        rf"skew\s+({number}),\s*"
        r"(\d+)\s+rroots",
        text,
    )

    if new_format:
        stats = {
            "E": float(new_format.group(1)),
            "lognorm": float(new_format.group(2)),
            "alpha": float(new_format.group(3)),
            "proj_alpha": float(new_format.group(4)),
            "real_roots": int(new_format.group(6)),
        }
    elif upstream_format:
        exp_e = float(upstream_format.group(1))
        lognorm = float(upstream_format.group(2))
        rroots = int(upstream_format.group(4))
        m_alpha = re.search(
            rf"alpha\(poly1\)\s*=\s*({number})\s*\(proj:\s*({number})\)",
            f"{text}\n{alpha_text or ''}",
        )
        alpha_val = float(m_alpha.group(1)) if m_alpha else (exp_e - lognorm)
        proj_alpha_val = float(m_alpha.group(2)) if m_alpha else 0.0
        stats = {
            "E": lognorm + alpha_val,
            "lognorm": lognorm,
            "alpha": alpha_val,
            "proj_alpha": proj_alpha_val,
            "real_roots": rroots,
        }
    else:
        raise ValueError(f"Unable to parse score line: {lines[-2]!r}")

    murphy = re.search(
        rf"MurphyE\s*\(\s*Bf=\s*({number}),\s*(?:Bg|Bf)=\s*({number}),\s*"
        rf"area=\s*({number})\s*\)\s*=\s*({number})",
        text,
    )
    if not murphy:
        raise ValueError(f"Unable to parse MurphyE line: {lines[-1]!r}")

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
