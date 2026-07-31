import argparse
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, TextIO, Tuple

import pandas as pd

from .parsing_utils import RE_CMD, parse_degree_from_cmd

RE_RAW_HEADER = re.compile(r"^#\s*Raw polynomial:\s*$")
RE_OPT_HEADER = re.compile(r"^#\s*Size-optimized polynomial:\s*$")

NUM = r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?"  # for scientific notation

RE_METRICS_POLYSELECT = re.compile(
    rf"^\s*(?:#\s*)?(?:(?P<prefix>raw)\s+)?"
    rf"exp_E\s+(?P<exp_E>{NUM}),\s*"
    rf"lognorm\s+(?P<lognorm>{NUM}),\s*"
    rf"skew\s+(?P<skew>{NUM}),\s*"
    rf"(?P<rroots>\d+)\s+rroots\s*$"
)


RE_METRICS_ADDITIONAL_INFO_POLYSELECT = re.compile(
    r"^\s*#\s*Found match for polynomials pair below:\s*"
    r"\((?P<p1>-?\d+),(?P<coll1>-?\d+)\)\s+"
    r"\((?P<p2>-?\d+),(?P<coll2>-?\d+)\)\s+"
    r"for\s+ad=(?P<ad>\d+),\s*"
    r"q=(?P<q>\d+),\s*"
    r"rq=(?P<rq>\d+),\s*"
    r"m0=(?P<m0>\d+)\s*$"
)

RE_HASH_POLYSELECT = re.compile(
    r"^\s*#?\s*Identifier of the sopt polynomials pair:\s*"
    r"(?P<identifier>[0-9a-fA-F]+)\s*$"
)

RE_KV_POLYSELECT = re.compile(
    r"^\s*(?:#\s*)?(?P<key>n|Y0|Y1|c\d+)\s*:\s*(?P<val>-?\d+)\s*$"
)


@dataclass
class PolynomialPolyselect:
    kind: str  # "raw", "opt"
    n: Optional[int] = None
    Y0: Optional[int] = None
    Y1: Optional[int] = None
    coeffs: Dict[int, int] = field(default_factory=dict)  #

    exp_E: Optional[float] = None
    lognorm: Optional[float] = None
    skew: Optional[float] = None
    rroots: Optional[int] = None

    def set_kv(self, key: str, val: int) -> None:
        if key == "n":
            self.n = val
        elif key == "Y0":
            self.Y0 = val
        elif key == "Y1":
            self.Y1 = val
        elif key.startswith("c"):
            deg = int(key[1:])
            self.coeffs[deg] = val

    def max_degree(self) -> Optional[int]:
        return max(self.coeffs) if self.coeffs else None

    def write(self, f: TextIO):
        """For now, only the size-optimized polynomial"""
        comment_prefix = "# " if self.kind == "raw" else ""
        for component in [
            self.n,
            self.Y0,
            self.Y1,
            self.exp_E,
            self.lognorm,
            self.skew,
            self.rroots,
        ]:
            assert component is not None
        if self.kind == "opt":
            f.write("# Size-optimized polynomial:\n")
        elif self.kind == "raw":
            f.write("# Raw polynomial:\n")
        f.write(comment_prefix + f"n: {self.n}\n")
        f.write(comment_prefix + f"Y0: {self.Y0}\n")
        f.write(comment_prefix + f"Y1: {self.Y1}\n")
        degree = len(self.coeffs)
        for i in range(degree):
            f.write(comment_prefix + f"c{i}: {self.coeffs[i]}\n")
        prefix_stats = "# " if self.kind == "opt" else "# raw "
        f.write(
            prefix_stats
            + f"exp_E {self.exp_E}, lognorm {self.lognorm}, skew {self.skew}, {self.rroots} rroots\n"
        )
        f.write("\n")


# (757,118179) (607,118179) for ad=5760, q=1739119, rq=2839251073683 m0=1450080425791141955
@dataclass
class RecordPolyselect:
    idx: int
    hash: Optional[str] = None

    # both polynomials in sopt context
    raw: Optional[PolynomialPolyselect] = None
    opt: Optional[PolynomialPolyselect] = None

    # extra data
    ad: Optional[int] = None
    q: Optional[int] = None
    rq: Optional[int] = None
    m0: Optional[int] = None
    collision_pair: Optional[Tuple] = None

    def write(self, f: TextIO):
        """Only write the size-optimized polynomial"""
        if self.raw is None or self.opt is None:
            raise ValueError
        else:
            self.raw.write(f)
            self.opt.write(f)
            # print the stats line
            assert self.collision_pair
            f.write(
                f"# Found match for polynomials pair below: ({self.collision_pair[0][0]},{self.collision_pair[0][1]}) ({self.collision_pair[1][0]},{self.collision_pair[1][1]}) for ad={self.ad}, q={self.q}, rq={self.rq}, m0={self.m0}\n"
            )
            f.write(f"# Identifier of the sopt polynomials pair: {self.hash}\n")
            f.write("\n")


def parse_log_polyselect(path: str) -> Tuple[int, Dict[int, RecordPolyselect]]:
    degree_arg: int = 0
    records: Dict[int, RecordPolyselect] = {}

    # global dummy counter
    next_idx = 0

    def new_record() -> RecordPolyselect:
        nonlocal next_idx
        next_idx += 1
        rec = RecordPolyselect(idx=next_idx)
        rec.idx = next_idx
        records[rec.idx] = rec
        return rec

    # polyselect state (indexed by current record idx, not ad)
    current_rec: Optional[RecordPolyselect] = None
    current_polynomial: Optional[PolynomialPolyselect] = None
    current_kind: Optional[str] = None  # "raw" / "opt"

    def close_polyselect_block() -> None:
        nonlocal current_polynomial, current_kind, current_rec
        if current_rec is None or current_polynomial is None or current_kind is None:
            current_polynomial = None
            current_kind = None
            return
        if current_kind == "raw":
            current_rec.raw = current_polynomial
        else:
            current_rec.opt = current_polynomial
        current_polynomial = None
        current_kind = None

    current_rec = new_record()
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")

            # capture cmdline degree_arg if present
            m = RE_CMD.match(line)
            if m and degree_arg == 0:
                degree_arg = parse_degree_from_cmd(m.group("cmd"))

            if RE_RAW_HEADER.match(line):
                close_polyselect_block()
                if current_rec is not None:
                    current_kind = "raw"
                    current_polynomial = PolynomialPolyselect(kind="raw")
                continue

            if RE_OPT_HEADER.match(line):
                close_polyselect_block()
                if current_rec is not None:
                    current_kind = "opt"
                    current_polynomial = PolynomialPolyselect(kind="opt")
                continue

            m = RE_KV_POLYSELECT.match(line)
            if m and current_polynomial is not None and current_kind is not None:
                current_polynomial.set_kv(m.group("key"), int(m.group("val")))
                continue

            m = RE_METRICS_POLYSELECT.match(line)
            if m and current_polynomial is not None and current_kind is not None:
                current_polynomial.exp_E = float(m.group("exp_E"))
                current_polynomial.lognorm = float(m.group("lognorm"))
                current_polynomial.skew = float(m.group("skew"))
                current_polynomial.rroots = int(m.group("rroots"))
                continue

            m = RE_METRICS_ADDITIONAL_INFO_POLYSELECT.match(line)
            if m and current_polynomial is not None and current_kind is not None:
                current_rec.ad = int(m.group("ad"))
                current_rec.q = int(m.group("q"))
                current_rec.rq = int(m.group("rq"))
                current_rec.m0 = int(m.group("m0"))
                current_rec.collision_pair = (
                    (int(m.group("p1")), int(m.group("coll1"))),
                    (int(m.group("p2")), int(m.group("coll2"))),
                )
                continue

            m = RE_HASH_POLYSELECT.match(line)
            if m and current_rec is not None:
                current_rec.hash = m.group("identifier")

                # record ends here; make sure any open poly is stored
                close_polyselect_block()

                # start next record
                current_rec = new_record()
                continue

    return degree_arg, records


def reexport_logs(records: Dict[int, RecordPolyselect], path: str):
    with open(path, "w") as f:
        for record in records.values():
            try:
                record.write(f)
            except ValueError:
                print("A None value was detexted while reexporting")
                continue


def finalize_rows_polyselect(
    records: Dict[int, RecordPolyselect],
) -> Tuple[List[str], List[Dict[str, Any]]]:
    max_deg = None
    for rec in records.values():
        for blk in (rec.raw, rec.opt):
            if blk and blk.coeffs:
                d = blk.max_degree()
                if d is not None:
                    max_deg = d if max_deg is None else max(max_deg, d)
    if max_deg is None:
        max_deg = -1

    base_cols = ["idx", "hash", "degree_arg", "n"]

    def poly_cols(prefix: str) -> List[str]:
        cols = [f"{prefix}_Y0", f"{prefix}_Y1"]
        cols += [f"{prefix}_c{i}" for i in range(max_deg + 1)]
        cols += [
            f"{prefix}_exp_E",
            f"{prefix}_lognorm",
            f"{prefix}_skew",
            f"{prefix}_rroots",
        ]
        return cols

    extra_cols = ["ad", "q", "rq", "m0", "p1", "p2", "collision"]

    header = base_cols + poly_cols("raw") + poly_cols("opt") + extra_cols
    rows: List[Dict[str, Any]] = []

    def fill_poly(
        row: Dict[str, Any], prefix: str, blk: Optional[PolynomialPolyselect]
    ) -> None:
        row[f"{prefix}_Y0"] = blk.Y0 if blk else None
        row[f"{prefix}_Y1"] = blk.Y1 if blk else None

        for i in range(max_deg + 1):
            row[f"{prefix}_c{i}"] = blk.coeffs.get(i) if (blk and blk.coeffs) else None

        row[f"{prefix}_exp_E"] = blk.exp_E if blk else None
        row[f"{prefix}_lognorm"] = blk.lognorm if blk else None
        row[f"{prefix}_skew"] = blk.skew if blk else None
        row[f"{prefix}_rroots"] = blk.rroots if blk else None

    for idx in sorted(records):
        rec = records[idx]
        if rec is None or rec.collision_pair is None:
            continue
        row: Dict[str, Any] = {
            "idx": rec.idx,
            "hash": rec.hash,
            "n": rec.raw.n if rec.raw else None,
            "degree_arg": None,  # set later
            "ad": rec.ad,
            "q": rec.q,
            "rq": rec.rq,
            "m0": rec.m0,
            "p1": rec.collision_pair[0][0],
            "p2": rec.collision_pair[1][0],
            "collision": rec.collision_pair[0][1],
        }

        fill_poly(row, "raw", rec.raw)
        fill_poly(row, "opt", rec.opt)
        rows.append(row)

    return header, rows


def write_csv_polyselect(
    out_path: str,
    degree_arg: Optional[int],
    records,
):
    header, rows = finalize_rows_polyselect(records)

    for r in rows:
        r["degree_arg"] = degree_arg

    df = pd.DataFrame(rows, columns=header)
    df.to_csv(out_path, index=False, encoding="utf-8")

    return df

def load_csv_polyselect(path):
    df = pd.read_csv(path, low_memory=False)
    for i in range(4 + 1):
        col = f"opt_c{i}"

        numeric = pd.to_numeric(df[col], errors="coerce")
        invalid = df[col].notna() & numeric.isna()

        # print(col, df[col].dtype)

        if invalid.any():
            print(df.loc[invalid, [col]])
    return df


def parse_polyselect_time(path):
    _RE_FLOAT = r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?"
    RE_TOTAL_CPU_TIME = re.compile(rf"^\# Stat: total phase took ({_RE_FLOAT})s")
    RE_SOPT_CPU_TIME = re.compile(rf"^\# Stat: size-optimization took ({_RE_FLOAT})s")
    with open(path, 'r') as f:
        for line in f:
            m = RE_TOTAL_CPU_TIME.match(line.strip())
            if m:
                time_cpu = m.group(1)
                continue
            m = RE_SOPT_CPU_TIME.match(line.strip())
            if m:
                time_sopt = m.group(1)
                continue

    return {
        "time total cpu": float(time_cpu),
        "time sopt": float(time_sopt)
    }



if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Parse cado-nfs polyselect (sopt only) logfile into CSV."
    )
    ap.add_argument("logfile", help="Path to polyselect(.log)")
    ap.add_argument(
        "-o", "--out", default=None, help="Output CSV path (default: <logfile>.csv)"
    )

    args = ap.parse_args()
    out = args.out or (args.logfile + ".csv")
    degree_arg, records = parse_log_polyselect(args.logfile)
    write_csv_polyselect(out, degree_arg, records)
    print(out)
