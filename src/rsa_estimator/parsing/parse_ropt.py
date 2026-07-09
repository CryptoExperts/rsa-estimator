import argparse
import csv
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

RE_HASH_ROPT = re.compile(
    r"^\s*#\s*Identifier of the ropt polynomials pair:\s*"
    r"(?P<hash>[0-9a-fA-F]+)$"
)

RE_INPUT_HEADER = re.compile(r"^###\s*input polynomial\s+(?P<i>\d+)\s*###\s*$")
RE_ROPT_HEADER = re.compile(r"^###\s*root-optimized polynomial\s+(?P<i>\d+)\s*###\s*$")

RE_KV_ROPT = re.compile(
    r"^\s*(?:#\s*)?(?P<key>n|Y0|Y1|c\d+|skew)\s*:\s*(?P<val>-?\d+(?:\.\d+)?)\s*$"
)

RE_METRICS_INPUT = re.compile(
    r"^\s*#\s*#?\s*side\s+(?P<side>\d+)\s+"
    r"lognorm\s+(?P<lognorm>-?\d+(?:\.\d+)?),\s*"
    r"exp_E\s+(?P<exp_E>-?\d+(?:\.\d+)?),\s*"
    r"alpha\s+(?P<alpha>-?\d+(?:\.\d+)?)\s*"
    r"\(proj\s+(?P<proj>-?\d+(?:\.\d+)?)\),\s*"
    r"(?P<rroots>\d+)\s+real\s+root(?:s)?\s*$"
)

RE_METRICS_ROPT = re.compile(
    r"^\s*#\s*side\s+(?P<side>\d+)\s+"
    r"lognorm\s+(?P<lognorm>-?\d+(?:\.\d+)?),\s*"
    r"E\s+(?P<E>-?\d+(?:\.\d+)?),\s*"
    r"alpha\s+(?P<alpha>-?\d+(?:\.\d+)?)\s*"
    r"\(proj\s+(?P<proj>-?\d+(?:\.\d+)?)\),\s*"
    r"(?P<rroots>\d+)\s+real\s+root(?:s)?\s*$"
)


RE_MURPHY_E = re.compile(
    r"^\s*#\s*side\s+(?P<side>\d+)\s+"
    r"MurphyE\("
    r"Bf=(?P<Bf>[+-]?\d+(?:\.\d+)?e[+-]?\d+),"
    r"Bg=(?P<Bg>[+-]?\d+(?:\.\d+)?e[+-]?\d+),"
    r"area=(?P<area>[+-]?\d+(?:\.\d+)?e[+-]?\d+)"
    r"\)=(?P<murphyE>[+-]?\d+(?:\.\d+)?e[+-]?\d+)\s*$"
)


@dataclass
class PolynomialRopt:
    kind: str  # "raw", "opt"
    n: Optional[int] = None
    Y0: Optional[int] = None
    Y1: Optional[int] = None
    coeffs: Dict[int, int] = field(default_factory=dict)  #

    E: Optional[float] = None  # exp for input, real for ropt
    lognorm: Optional[float] = None
    alpha: Optional[float] = None
    proj_alpha: Optional[float] = None
    skew: Optional[float] = None
    rroots: Optional[int] = None

    def set_kv(self, key: str, val: str) -> None:
        if key == "n":
            self.n = int(val)
        elif key == "Y0":
            self.Y0 = int(val)
        elif key == "Y1":
            self.Y1 = int(val)
        elif key.startswith("c"):
            deg = int(key[1:])
            self.coeffs[deg] = int(val)
        elif key == "skew":
            self.skew = float(val)

    def max_degree(self) -> Optional[int]:
        return max(self.coeffs) if self.coeffs else None


@dataclass
class RecordRopt:
    idx: int
    hash: Optional[str] = None

    # both polynomials in ropt context
    input: Optional[PolynomialRopt] = None
    ropt: Optional[PolynomialRopt] = None

    # stats
    murphyE: Optional[float] = None
    murphy_side: Optional[int] = None
    murphy_Bf: Optional[float] = None
    murphy_Bg: Optional[float] = None
    murphy_area: Optional[float] = None


def parse_log_ropt(path: str) -> Tuple[int, Dict[int, RecordRopt]]:
    degree_arg: int = 0
    records: Dict[int, RecordRopt] = {}

    # global dummy counter
    next_idx = 0

    def new_record() -> RecordRopt:
        nonlocal next_idx
        next_idx += 1
        rec = RecordRopt(idx=next_idx)
        rec.idx = next_idx
        records[rec.idx] = rec
        return rec

    # polyselect state (indexed by current record idx, not ad)
    current_rec: Optional[RecordRopt] = None
    current_polynomial: Optional[PolynomialRopt] = None
    current_kind: Optional[str] = None  # "input" / "ropt"

    def close_polyselect_block() -> None:
        nonlocal current_polynomial, current_kind, current_rec
        if current_rec is None or current_polynomial is None or current_kind is None:
            current_polynomial = None
            current_kind = None
            return
        if current_kind == "input":
            current_rec.input = current_polynomial
        else:
            current_rec.ropt = current_polynomial
        current_polynomial = None
        current_kind = None

    current_rec = new_record()
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")

            if RE_INPUT_HEADER.match(line):
                close_polyselect_block()
                if current_rec is not None:
                    current_kind = "input"
                    current_polynomial = PolynomialRopt(kind="input")
                continue

            m = RE_HASH_ROPT.match(line)
            if m and current_polynomial is not None:
                current_rec.hash = str(m.group("hash"))
                continue

            if RE_ROPT_HEADER.match(line):
                close_polyselect_block()
                if current_rec is not None:
                    current_kind = "ropt"
                    current_polynomial = PolynomialRopt(kind="ropt")
                continue

            m = RE_KV_ROPT.match(line)
            if m and current_polynomial is not None and current_kind is not None:
                current_polynomial.set_kv(m.group("key"), m.group("val"))
                continue

            m = RE_METRICS_INPUT.match(line)
            if m and current_polynomial is not None and current_kind is not None:
                current_polynomial.E = float(m.group("exp_E"))
                current_polynomial.lognorm = float(m.group("lognorm"))
                current_polynomial.alpha = float(m.group("alpha"))
                current_polynomial.proj_alpha = float(m.group("proj"))
                current_polynomial.rroots = int(m.group("rroots"))
                continue

            m = RE_METRICS_ROPT.match(line)
            if m and current_polynomial is not None and current_kind is not None:
                current_polynomial.E = float(m.group("E"))  # different here
                current_polynomial.lognorm = float(m.group("lognorm"))
                current_polynomial.alpha = float(m.group("alpha"))
                current_polynomial.proj_alpha = float(m.group("proj"))
                current_polynomial.rroots = int(m.group("rroots"))
                continue

            m = RE_MURPHY_E.match(line)
            if m and current_rec is not None and current_kind is not None:
                current_rec.murphyE = float(m.group("murphyE"))  # different here
                current_rec.murphy_Bf = float(m.group("Bf"))
                current_rec.murphy_Bg = float(m.group("Bg"))
                current_rec.murphy_area = float(m.group("area"))

                # record ends here; make sure any open poly is stored
                close_polyselect_block()

                # start next record
                current_rec = new_record()
                continue

    return degree_arg, records


def finalize_rows_ropt(
    records: Dict[int, RecordRopt],
) -> Tuple[List[str], List[Dict[str, Any]]]:
    max_deg = None
    for rec in records.values():
        for blk in (rec.input, rec.ropt):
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
        if prefix == "input":
            cols += [
                "input_exp_E",
            ]
        else:
            cols += [
                "ropt_E",
            ]
        cols += [
            f"{prefix}_lognorm",
            f"{prefix}_skew",
            f"{prefix}_rroots",
            f"{prefix}_alpha",
            f"{prefix}_proj_alpha",
        ]
        return cols

    header = (
        base_cols
        + poly_cols("input")
        + poly_cols("ropt")
        + ["murphyE", "Bf", "Bg", "area"]
    )

    rows: List[Dict[str, Any]] = []

    def fill_poly(
        row: Dict[str, Any], prefix: str, blk: Optional[PolynomialRopt]
    ) -> None:
        row[f"{prefix}_Y0"] = blk.Y0 if blk else None
        row[f"{prefix}_Y1"] = blk.Y1 if blk else None

        for i in range(max_deg + 1):
            row[f"{prefix}_c{i}"] = blk.coeffs.get(i) if (blk and blk.coeffs) else None

        if prefix == "input":
            row[f"{prefix}_exp_E"] = blk.E if blk else None
        else:
            row[f"{prefix}_E"] = blk.E if blk else None
        row[f"{prefix}_lognorm"] = blk.lognorm if blk else None
        row[f"{prefix}_skew"] = blk.skew if blk else None

        row[f"{prefix}_rroots"] = blk.rroots if blk else None
        row[f"{prefix}_alpha"] = blk.rroots if blk else None
        row[f"{prefix}_proj_alpha"] = blk.rroots if blk else None

    for idx in sorted(records):
        rec = records[idx]
        if rec.input is None or rec.ropt is None:
            continue
        assert rec.input.n == rec.ropt.n
        row: Dict[str, Any] = {
            "idx": rec.idx,
            "hash": rec.hash,
            "n": rec.input.n if rec.input else None,
            "degree_arg": None,  # set later
        }

        fill_poly(row, "input", rec.input)
        fill_poly(row, "ropt", rec.ropt)

        row["murphyE"] = rec.murphyE
        row["Bf"] = rec.murphy_Bf
        row["Bg"] = rec.murphy_Bg
        row["area"] = rec.murphy_area

        rows.append(row)

    return header, rows


def write_csv_ropt(
    out_path: str,
    degree_arg: Optional[int],
    records,
) -> None:
    header, rows = finalize_rows_ropt(records)

    for r in rows:
        r["degree_arg"] = degree_arg

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Parse cado-nfs polyselect (ropt only) logfile into CSV."
    )
    ap.add_argument("logfile", help="Path to polyselect_ropt(.log)")
    ap.add_argument(
        "-o", "--out", default=None, help="Output CSV path (default: <logfile>.csv)"
    )

    args = ap.parse_args()
    out = args.out or (args.logfile + ".csv")
    degree_arg, records = parse_log_ropt(args.logfile)
    write_csv_ropt(out, degree_arg, records)
    print(out)
