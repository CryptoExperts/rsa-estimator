import re
from dataclasses import dataclass

import polars as pl


@dataclass(frozen=True)
class Cell:
    a: float
    pa: float
    b: float
    pb: float


CELL_RE = re.compile(
    r"(?P<a>\d+(?:\.\d+)?)@(?P<pa>\d+)%\+"
    r"(?P<b>\d+(?:\.\d+)?)@(?P<pb>\d+)%"
)


def make_row_re(cols):
    cell = r"\d+(?:\.\d+)?@\d+%\+\d+(?:\.\d+)?@\d+%"
    return re.compile(rf"^\|(?:{cell})(?:\s+{cell}){{{cols - 1}}}\|$")


def parse_cell(text):
    match = CELL_RE.fullmatch(text)

    if not match:
        raise ValueError(f"invalid cell: {text!r}")

    return Cell(
        a=float(match["a"]),
        pa=float(match["pa"]) / 100,
        b=float(match["b"]),
        pb=float(match["pb"]) / 100,
    )


def parse_matrix(text, rows, cols):
    matrix = []

    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        line = line.strip("|")
        parts = line.split()

        if len(parts) != cols:
            raise ValueError(f"expected {cols} columns, got {len(parts)} in {line!r}")

        matrix.append([parse_cell(part) for part in parts])

    if len(matrix) != rows:
        raise ValueError(f"expected {rows} rows, got {len(matrix)}")

    return matrix


def iter_matrix_blocks_from_file(path, rows, cols):
    row_re = make_row_re(cols)
    block = []

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()

            if row_re.fullmatch(line):
                block.append(line)

                if len(block) == rows:
                    yield "\n".join(block)
                    block = []
            else:
                block = []


def parse_matrices_from_file(path, rows, cols):
    matrices = []

    for block in iter_matrix_blocks_from_file(path, rows, cols):
        matrices.append(parse_matrix(block, rows, cols))

    return matrices


def export_matrix_to_df(matrix):
    df = pl.DataFrame(
        {
            f"c{i}": [
                {
                    "a": cell.a,
                    "pa": cell.pa,
                    "b": cell.b,
                    "pb": cell.pb,
                }
                for cell in column
            ]
            for i, column in enumerate(zip(*matrix))
        }
    )
    return df
