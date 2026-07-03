import re
import sys
from dataclasses import dataclass

import polars as pl


###### Parsing the  "grid of cores" #########
# TODO: this may be unnecessary for our use-case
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


##### Parsing of the "summary" at the end of the file
DAYS = r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)"
MONTHS = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
FLOAT = r"\d+(?:\.\d+)?"


RE_SUMMARY = re.compile(rf"""krylov: N=(?P<N>\d+) ; ETA \(N=(?P<N_eta>\d+)\): (?P<date>{DAYS}\s+{MONTHS}\s+\d+\s+\d{{2}}:\d{{2}}:\d{{2}}\s+\d{{4}}) \[(?P<total_time>{FLOAT}) s/iter\]
krylov done N=\d+ ; CPU0: (?P<cpu_time>{FLOAT}) s/iter \[{FLOAT}\.\.{FLOAT}\], (?P<ns_per_Gitems>{FLOAT}) ns/(?P<Gitems>{FLOAT})Gitems
krylov done N=\d+ ; cpu-wait0: (?P<cpu_wait>{FLOAT}) s/iter \[{FLOAT}\.\.{FLOAT}\]
krylov done N=\d+ ; COMM0: (?P<comm>{FLOAT}) s/iter \[{FLOAT}\.\.{FLOAT}\]
krylov done N=\d+ ; comm-wait0: (?P<comm_wait>{FLOAT}) s/iter \[{FLOAT}\.\.{FLOAT}\]""")


def parse_log_krylov(path):
    with open(path, "r") as f:
        lines = f.read()
    m = RE_SUMMARY.search(lines)
    if m is None:
        raise ValueError(f"Unable to parse the file {path}")
    return m.groupdict()


if __name__ == "__main__":
    parse_log_krylov(
        "/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/pipeline/data/125/linalg/krylov.log"
    )
