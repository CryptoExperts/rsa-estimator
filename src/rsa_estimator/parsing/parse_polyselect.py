import argparse
import re
from dataclasses import dataclass, field
from typing import Any, TextIO

import pandas as pd

from .parsing_utils import RE_CMD, parse_degree_from_cmd

RE_RAW_HEADER = re.compile(r"^\s*#\s*Raw polynomial:\s*$")
RE_OPT_HEADER = re.compile(r"^\s*#\s*Size-optimized polynomial:\s*$")

NUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"

RE_METRICS_POLYSELECT = re.compile(
    rf"^\s*(?:#\s*)?(?:raw\s+)?"
    rf"exp_E\s+(?P<exp_E>{NUM}),\s*"
    rf"lognorm\s+(?P<lognorm>{NUM}),\s*"
    rf"skew\s+(?P<skew>{NUM}),\s*"
    rf"(?P<rroots>\d+)\s+rroots\s*$"
)

RE_KV_POLYSELECT = re.compile(
    r"^\s*(?:#\s*)?(?P<key>n|Y0|Y1|c\d+)\s*:\s*(?P<val>[+-]?\d+)\s*$"
)


@dataclass
class PolynomialPolyselect:
    kind: str  # "raw" or "opt"

    n: int | None = None
    Y0: int | None = None
    Y1: int | None = None
    coeffs: dict[int, int] = field(default_factory=dict)

    exp_E: float | None = None
    lognorm: float | None = None
    skew: float | None = None
    rroots: int | None = None

    def set_kv(self, key: str, val: int) -> None:
        if key == "n":
            self.n = val
        elif key == "Y0":
            self.Y0 = val
        elif key == "Y1":
            self.Y1 = val
        elif key.startswith("c"):
            self.coeffs[int(key[1:])] = val

    def max_degree(self) -> int | None:
        return max(self.coeffs) if self.coeffs else None

    def write(self, f: TextIO) -> None:
        if self.kind not in {"raw", "opt"}:
            raise ValueError(f"Unknown polynomial kind: {self.kind}")

        required = (
            self.n,
            self.Y0,
            self.Y1,
            self.exp_E,
            self.lognorm,
            self.skew,
            self.rroots,
        )
        if any(value is None for value in required) or not self.coeffs:
            raise ValueError(f"Incomplete {self.kind} polynomial")

        is_raw = self.kind == "raw"
        comment_prefix = "# " if is_raw else ""
        title = "Raw" if is_raw else "Size-optimized"

        f.write(f"# {title} polynomial:\n")
        f.write(f"{comment_prefix}n: {self.n}\n")
        f.write(f"{comment_prefix}Y0: {self.Y0}\n")
        f.write(f"{comment_prefix}Y1: {self.Y1}\n")

        f.writelines(
            f"{comment_prefix}c{i}: {coefficient}\n"
            for i, coefficient in sorted(self.coeffs.items())
        )
        f.write(f"{comment_prefix}skew: {self.skew}\n")

        stats_prefix = "# raw " if is_raw else "# "
        f.write(
            f"{stats_prefix}exp_E {self.exp_E}, "
            f"lognorm {self.lognorm}, "
            f"skew {self.skew}, "
            f"{self.rroots} rroots\n\n"
        )


@dataclass
class RecordPolyselect:
    idx: int
    raw: PolynomialPolyselect | None = None
    opt: PolynomialPolyselect | None = None

    def write(self, f: TextIO) -> None:
        if self.raw is None and self.opt is None:
            raise ValueError(f"Empty record: {self.idx}")

        for polynomial in (self.raw, self.opt):
            if polynomial is not None:
                polynomial.write(f)


def parse_log_polyselect(path: str) -> tuple[int, dict[int, RecordPolyselect]]:
    degree_arg = 0
    records: dict[int, RecordPolyselect] = {}

    current_rec: RecordPolyselect | None = None
    current_polynomial: PolynomialPolyselect | None = None

    def new_record() -> RecordPolyselect:
        rec = RecordPolyselect(idx=len(records) + 1)
        records[rec.idx] = rec
        return rec

    def close_polyselect_block() -> None:
        nonlocal current_polynomial

        if current_rec is not None and current_polynomial is not None:
            if current_polynomial.kind == "raw":
                current_rec.raw = current_polynomial
            else:
                current_rec.opt = current_polynomial

        current_polynomial = None

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\r\n")

            m = RE_CMD.match(line)
            if m and degree_arg == 0:
                degree_arg = parse_degree_from_cmd(m.group("cmd"))

            if RE_RAW_HEADER.match(line):
                close_polyselect_block()
                current_rec = new_record()
                current_polynomial = PolynomialPolyselect(kind="raw")
                continue

            if RE_OPT_HEADER.match(line):
                close_polyselect_block()

                # Pair with the preceding raw polynomial, if available.
                if current_rec is None or current_rec.opt is not None:
                    current_rec = new_record()

                current_polynomial = PolynomialPolyselect(kind="opt")
                continue

            if current_polynomial is None:
                continue

            m = RE_KV_POLYSELECT.match(line)
            if m:
                current_polynomial.set_kv(
                    m.group("key"),
                    int(m.group("val")),
                )
                continue

            m = RE_METRICS_POLYSELECT.match(line)
            if m:
                current_polynomial.exp_E = float(m.group("exp_E"))
                current_polynomial.lognorm = float(m.group("lognorm"))
                current_polynomial.skew = float(m.group("skew"))
                current_polynomial.rroots = int(m.group("rroots"))

    close_polyselect_block()
    return degree_arg, records


def reexport_logs(
    records: dict[int, RecordPolyselect],
    path: str,
) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for record in records.values():
            record.write(f)


def finalize_rows_polyselect(
    records: dict[int, RecordPolyselect],
) -> tuple[list[str], list[dict[str, Any]]]:
    max_deg = max(
        (
            degree
            for rec in records.values()
            for polynomial in (rec.raw, rec.opt)
            if polynomial is not None
            for degree in polynomial.coeffs
        ),
        default=-1,
    )

    def poly_cols(prefix: str) -> list[str]:
        return (
            [f"{prefix}_Y0", f"{prefix}_Y1"]
            + [f"{prefix}_c{i}" for i in range(max_deg + 1)]
            + [
                f"{prefix}_exp_E",
                f"{prefix}_lognorm",
                f"{prefix}_skew",
                f"{prefix}_rroots",
            ]
        )

    header = ["idx", "degree_arg", "n"] + poly_cols("raw") + poly_cols("opt")
    rows: list[dict[str, Any]] = []

    def fill_poly(
        row: dict[str, Any],
        prefix: str,
        polynomial: PolynomialPolyselect | None,
    ) -> None:
        for key in ("Y0", "Y1", "exp_E", "lognorm", "skew", "rroots"):
            row[f"{prefix}_{key}"] = (
                getattr(polynomial, key) if polynomial is not None else None
            )

        for i in range(max_deg + 1):
            row[f"{prefix}_c{i}"] = (
                polynomial.coeffs.get(i) if polynomial is not None else None
            )

    for idx in sorted(records):
        rec = records[idx]
        if rec.raw is None and rec.opt is None:
            continue

        n = next(
            (
                polynomial.n
                for polynomial in (rec.raw, rec.opt)
                if polynomial is not None and polynomial.n is not None
            ),
            None,
        )

        row: dict[str, Any] = {
            "idx": rec.idx,
            "degree_arg": None,  # Set by write_csv_polyselect.
            "n": n,
        }

        fill_poly(row, "raw", rec.raw)
        fill_poly(row, "opt", rec.opt)
        rows.append(row)

    key_cols = (
        [f"opt_c{i}" for i in range(max_deg, -1, -1)]
        + ["opt_Y1", "opt_Y0"]
        + [f"raw_c{i}" for i in range(max_deg, -1, -1)]
        + ["raw_Y1", "raw_Y0"]
    )
    rows.sort(
        key=lambda r: tuple(
            (0, 0) if r.get(col) is None else (1, int(r[col])) for col in key_cols
        )
    )
    for idx, row in enumerate(rows, 1):
        row["idx"] = idx

    return header, rows


def write_csv_polyselect(
    out_path: str,
    degree_arg: int | None,
    records: dict[int, RecordPolyselect],
) -> pd.DataFrame:
    header, rows = finalize_rows_polyselect(records)

    for row in rows:
        row["degree_arg"] = degree_arg

    # Preserve arbitrary-size integers without conversion to float.
    df = pd.DataFrame(rows, columns=header, dtype=object)
    df.to_csv(out_path, index=False, encoding="utf-8")
    return df


def load_csv_polyselect(path: str, degree: int) -> pd.DataFrame:
    integer_columns = [
        f"{prefix}_{key}"
        for prefix in ("raw", "opt")
        for key in ["Y0", "Y1"] + [f"c{i}" for i in range(degree + 1)]
    ]

    # Read large integers as strings first to avoid precision loss.
    df = pd.read_csv(
        path,
        usecols=lambda column: column != "n",
        dtype={column: "string" for column in integer_columns},
        low_memory=False,
    )

    for column in integer_columns:
        if column in df.columns:
            df[column] = pd.Series(
                [int(value) if pd.notna(value) else None for value in df[column]],
                index=df.index,
                dtype=object,
            )

    return df


def parse_polyselect_time(path: str) -> dict[str, float]:
    re_total_cpu_time = re.compile(rf"^#\s*Stat:\s*total phase took\s+({NUM})s")
    re_sopt_cpu_time = re.compile(rf"^#\s*Stat:\s*size-optimization took\s+({NUM})s")

    time_cpu: float | None = None
    time_sopt: float | None = None

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()

            m = re_total_cpu_time.match(line)
            if m:
                time_cpu = float(m.group(1))
                continue

            m = re_sopt_cpu_time.match(line)
            if m:
                time_sopt = float(m.group(1))

    if time_cpu is None or time_sopt is None:
        missing = []
        if time_cpu is None:
            missing.append("total phase")
        if time_sopt is None:
            missing.append("size-optimization")
        raise ValueError(f"Missing timing information: {', '.join(missing)}")

    return {
        "time total cpu": time_cpu,
        "time sopt": time_sopt,
    }


def cli():
    ap = argparse.ArgumentParser(
        description="Parse a CADO-NFS polyselect logfile into CSV."
    )
    ap.add_argument("logfile", help="Path to the polyselect logfile")
    ap.add_argument(
        "-o",
        "--out",
        default=None,
        help="Output CSV path (default: <logfile>.csv)",
    )

    args = ap.parse_args()
    out = args.out or (args.logfile + ".csv")

    degree_arg, records = parse_log_polyselect(args.logfile)
    write_csv_polyselect(out, degree_arg, records)
    print(out)
