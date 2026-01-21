#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import csv
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, TextIO, Tuple

RE_CMD = re.compile(r"^#\s+\([0-9a-f+]+\)\s+(?P<cmd>.+)$")
RE_DEGREE = re.compile(r"(?:^|\s)-degree\s+(?P<deg>-?\d+)(?:\s|$)")

# polyselect (phase 1)
RE_THREAD_COMPLETED = re.compile(
    r"^#\s*thread\s+(?P<thread>\d+)\s+completed\s+ad=(?P<ad>-?\d+)\s+at\s+time=(?P<time>[0-9.]+)s\s*;\s*ad:\s*(?P<ad_time>[0-9.]+)s\s*$"
)
RE_RAW_HEADER = re.compile(r"^#\s*Raw polynomial:\s*$")
RE_OPT_HEADER = re.compile(r"^#\s*Size-optimized polynomial:\s*$")

# ropt (phase 2)
RE_ROPT_INPUT_HEADER = re.compile(r"^###\s*input polynomial\s+(?P<i>\d+)\s*###\s*$")
RE_ROPT_OUT_HEADER = re.compile(
    r"^###\s*root-optimized polynomial\s+(?P<i>\d+)\s*###\s*$"
)
RE_ROPT_OUT_HEADER = re.compile(
    r"^###\s*root-optimized polynomial\s+(?P<i>\d+)\s*###\s*$"
)

# Common polynomial KV (with or without "#")
RE_KV = re.compile(r"^\s*(?:#\s*)?(?P<key>n|Y0|Y1|c\d+)\s*:\s*(?P<val>-?\d+)\s*$")

# Skew (with or without "#")
RE_SKEW = re.compile(r"^\s*(?:#\s*)?skew\s*:\s*(?P<skew>-?\d+(?:\.\d+)?)\s*$")

# polyselect metrics line (raw or opt)
RE_METRICS_POLYSELECT = re.compile(
    r"^\s*(?:#\s*)?(?:(?P<prefix>raw)\s+)?"
    r"exp_E\s+(?P<exp_E>-?\d+(?:\.\d+)?),\s*"
    r"lognorm\s+(?P<lognorm>-?\d+(?:\.\d+)?),\s*"
    r"skew\s+(?P<skew>-?\d+(?:\.\d+)?),\s*"
    r"(?P<rroots>\d+)\s+rroots\s*$"
)

# side line (both formats)
RE_SIDE_LINE = re.compile(
    r"^\s*(?:#\s*)?#\s*side\s+(?P<side>\d+)\s+lognorm\s+(?P<lognorm>-?\d+(?:\.\d+)?),\s*"
    r"(?P<e_label>exp_E|E)\s+(?P<E>-?\d+(?:\.\d+)?),\s*alpha\s+(?P<alpha>-?\d+(?:\.\d+)?)\s*"
    r"\(proj\s+(?P<proj>-?\d+(?:\.\d+)?)\),\s*(?P<roots>\d+)\s+real\s+roots?\s*$"
)

# MurphyE line (ropt output)
RE_MURPHYE = re.compile(
    r"^\s*#\s*side\s+(?P<side>\d+)\s+MurphyE\("
    r"Bf=(?P<Bf>[-+0-9.eE]+),Bg=(?P<Bg>[-+0-9.eE]+),area=(?P<area>[-+0-9.eE]+)\)"
    r"=(?P<murphyE>[-+0-9.eE]+)\s*$"
)


@dataclass
class PolyBlock:
    kind: str  # "raw", "opt", "input", "ropt"
    n: Optional[int] = None
    Y0: Optional[int] = None
    Y1: Optional[int] = None
    coeffs: Dict[int, int] = field(default_factory=dict)  # degree -> value

    exp_E: Optional[float] = None  # polyselect exp_E or ropt input exp_E
    E: Optional[float] = None  # ropt output E
    lognorm: Optional[float] = None
    skew: Optional[float] = None
    rroots: Optional[int] = None

    side_metrics: Optional[Dict[str, Any]] = None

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
        assert self.kind == "opt"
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
        f.write("# Size-optimized polynomial:\n")
        f.write(f"n: {self.n}\n")
        f.write(f"Y0: {self.Y0}\n")
        f.write(f"Y1: {self.Y1}\n")
        degree = len(self.coeffs)
        for i in range(degree):
            f.write(f"c{i}: {self.coeffs[i]}\n")
        f.write(
            f"# exp_E {self.exp_E}, lognorm {self.lognorm}, skew {self.skew}, {self.rroots} rroots\n"
        )
        f.write("\n")


@dataclass
class Record:
    idx: int

    # polyselect context
    raw: Optional[PolyBlock] = None
    opt: Optional[PolyBlock] = None

    # ropt context
    input_poly: Optional[PolyBlock] = None
    ropt_poly: Optional[PolyBlock] = None

    # stats
    murphyE: Optional[float] = None
    murphy_side: Optional[int] = None
    murphy_Bf: Optional[float] = None
    murphy_Bg: Optional[float] = None
    murphy_area: Optional[float] = None

    def write(self, f: TextIO):
        """Only write the size-optimized polynomial"""
        assert self.opt is not None
        self.opt.write(f)


def parse_degree_from_cmd(cmdline: str) -> Optional[int]:
    m = RE_DEGREE.search(cmdline)
    return int(m.group("deg")) if m else None


def finalize_rows(records: Dict[int, Record]) -> Tuple[List[str], List[Dict[str, Any]]]:
    max_deg = None
    for rec in records.values():
        for blk in (rec.raw, rec.opt, rec.input_poly, rec.ropt_poly):
            if blk and blk.coeffs:
                d = blk.max_degree()
                if d is not None:
                    max_deg = d if max_deg is None else max(max_deg, d)
    if max_deg is None:
        max_deg = -1

    base_cols = [
        "idx",
        "degree_arg",
    ]

    def poly_cols(prefix: str) -> List[str]:
        cols = [f"{prefix}_n", f"{prefix}_Y0", f"{prefix}_Y1"]
        cols += [f"{prefix}_c{i}" for i in range(max_deg + 1)]
        cols += [
            f"{prefix}_exp_E",
            f"{prefix}_E",
            f"{prefix}_lognorm",
            f"{prefix}_skew",
            f"{prefix}_rroots",
        ]
        cols += [
            f"{prefix}_side",
            f"{prefix}_side_lognorm",
            f"{prefix}_side_exp_E",
            f"{prefix}_side_E",
            f"{prefix}_side_alpha",
            f"{prefix}_side_proj",
            f"{prefix}_side_roots",
        ]
        return cols

    murphy_cols = [
        "murphyE",
        "murphy_side",
        "murphy_Bf",
        "murphy_Bg",
        "murphy_area",
    ]

    header = (
        base_cols
        + poly_cols("raw")
        + poly_cols("opt")
        + poly_cols("input")
        + poly_cols("ropt")
        + murphy_cols
    )
    rows: List[Dict[str, Any]] = []

    def fill_poly(row: Dict[str, Any], prefix: str, blk: Optional[PolyBlock]) -> None:
        row[f"{prefix}_n"] = blk.n if blk else None
        row[f"{prefix}_Y0"] = blk.Y0 if blk else None
        row[f"{prefix}_Y1"] = blk.Y1 if blk else None

        for i in range(max_deg + 1):
            row[f"{prefix}_c{i}"] = blk.coeffs.get(i) if (blk and blk.coeffs) else None

        row[f"{prefix}_exp_E"] = blk.exp_E if blk else None
        row[f"{prefix}_E"] = blk.E if blk else None
        row[f"{prefix}_lognorm"] = blk.lognorm if blk else None
        row[f"{prefix}_skew"] = blk.skew if blk else None
        row[f"{prefix}_rroots"] = blk.rroots if blk else None

    for idx in sorted(records):
        rec = records[idx]
        row: Dict[str, Any] = {
            "idx": rec.idx,
            "degree_arg": None,  # set later
        }

        fill_poly(row, "raw", rec.raw)
        fill_poly(row, "opt", rec.opt)
        fill_poly(row, "input", rec.input_poly)
        fill_poly(row, "ropt", rec.ropt_poly)

        row["murphyE"] = rec.murphyE
        row["murphy_side"] = rec.murphy_side
        row["murphy_Bf"] = rec.murphy_Bf
        row["murphy_Bg"] = rec.murphy_Bg
        row["murphy_area"] = rec.murphy_area

        rows.append(row)

    return header, rows


def parse_log(path: str) -> Tuple[Optional[int], Dict[int, Record]]:
    degree_arg: Optional[int] = None
    records: Dict[int, Record] = {}

    # global dummy counter
    next_idx = 0

    def new_record() -> Record:
        nonlocal next_idx
        next_idx += 1
        rec = Record(idx=next_idx)
        records[rec.idx] = rec
        return rec

    # polyselect state (indexed by current record idx, not ad)
    ropt_mode = False
    current_rec: Optional[Record] = None
    current_block: Optional[PolyBlock] = None
    current_kind: Optional[str] = None  # "raw" / "opt"

    # ropt state (map polynomial number i -> record idx)
    ropt_i_to_idx: Dict[int, int] = {}
    ropt_stage: Optional[str] = None  # "input" / "ropt"
    ropt_block: Optional[PolyBlock] = None
    ropt_current_i: Optional[int] = None

    def get_ropt_record(i: int) -> Record:
        if i not in ropt_i_to_idx:
            rec = new_record()
            # IMPORTANT: ropt mode => do not set rec.ad at all
            ropt_i_to_idx[i] = rec.idx
            return rec
        return records[ropt_i_to_idx[i]]

    def close_polyselect_block() -> None:
        nonlocal current_block, current_kind, current_rec
        if current_rec is None or current_block is None or current_kind is None:
            current_block = None
            current_kind = None
            return
        if current_kind == "raw":
            current_rec.raw = current_block
        else:
            current_rec.opt = current_block
        current_block = None
        current_kind = None

    def close_ropt_block() -> None:
        nonlocal ropt_block, ropt_stage, ropt_current_i
        if ropt_block is None or ropt_stage is None or ropt_current_i is None:
            ropt_block = None
            ropt_stage = None
            ropt_current_i = None
            return
        rec = get_ropt_record(ropt_current_i)
        if ropt_stage == "input":
            rec.input_poly = ropt_block
        else:
            rec.ropt_poly = ropt_block
        ropt_block = None
        ropt_stage = None

    current_rec = new_record()
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")

            # detect ropt mode early
            if (
                "polyselect_ropt" in line
                or RE_ROPT_INPUT_HEADER.match(line)
                or RE_ROPT_OUT_HEADER.match(line)
            ):
                ropt_mode = True

            # capture cmdline degree_arg if present
            m = RE_CMD.match(line)
            if m and degree_arg is None:
                degree_arg = parse_degree_from_cmd(m.group("cmd"))

            if not ropt_mode:
                # -------- polyselect parsing --------
                # m = RE_THREAD_COMPLETED.match(line)
                # if m:
                #     # close any dangling poly block
                #     close_polyselect_block()

                #     current_rec = new_record()
                #     current_rec.ad = int(m.group("ad"))
                #     current_rec.thread = int(m.group("thread"))
                #     current_rec.time = float(m.group("time"))
                #     current_rec.ad_time = float(m.group("ad_time"))

                #     current_block = None
                #     current_kind = None
                #     continue

                if RE_RAW_HEADER.match(line):
                    if current_rec is not None:
                        current_kind = "raw"
                        current_block = PolyBlock(kind="raw")
                    continue

                if RE_OPT_HEADER.match(line):
                    if current_rec is not None:
                        current_kind = "opt"
                        current_block = PolyBlock(kind="opt")
                    continue

                m = RE_KV.match(line)
                if m and current_block is not None and current_kind is not None:
                    current_block.set_kv(m.group("key"), int(m.group("val")))
                    continue

                m = RE_METRICS_POLYSELECT.match(line)
                if m and current_block is not None and current_kind is not None:
                    current_block.exp_E = float(m.group("exp_E"))
                    current_block.lognorm = float(m.group("lognorm"))
                    current_block.skew = float(m.group("skew"))
                    current_block.rroots = int(m.group("rroots"))

                    finished_kind = current_kind
                    close_polyselect_block()

                    # Start a new row ONLY after opt is done (raw+opt pair completed)
                    if finished_kind == "opt":
                        current_rec = new_record()

                    current_block = None
                    current_kind = None
                    continue

                continue

            # -------- ropt parsing --------
            m = RE_ROPT_INPUT_HEADER.match(line)
            if m:
                close_ropt_block()
                ropt_current_i = int(m.group("i"))
                ropt_stage = "input"
                ropt_block = PolyBlock(kind="input")
                # make sure record exists (but DO NOT set ad)
                _ = get_ropt_record(ropt_current_i)
                continue

            m = RE_ROPT_OUT_HEADER.match(line)
            if m:
                close_ropt_block()
                ropt_current_i = int(m.group("i"))
                ropt_stage = "ropt"
                ropt_block = PolyBlock(kind="ropt")
                _ = get_ropt_record(ropt_current_i)
                continue

            m = RE_KV.match(line)
            if m and ropt_block is not None and ropt_stage is not None:
                ropt_block.set_kv(m.group("key"), int(m.group("val")))
                continue

            m = RE_SKEW.match(line)
            if m and ropt_block is not None and ropt_stage is not None:
                ropt_block.skew = float(m.group("skew"))
                continue

            m = RE_SIDE_LINE.match(line)
            if m and ropt_block is not None and ropt_stage is not None:
                sm = {
                    "side": int(m.group("side")),
                    "lognorm": float(m.group("lognorm")),
                    "alpha": float(m.group("alpha")),
                    "proj": float(m.group("proj")),
                    "roots": int(m.group("roots")),
                }
                if m.group("e_label") == "exp_E":
                    sm["exp_E"] = float(m.group("E"))
                    # keep convenient copies
                    ropt_block.exp_E = float(m.group("E"))
                else:
                    sm["E"] = float(m.group("E"))
                    ropt_block.E = float(m.group("E"))

                ropt_block.lognorm = float(m.group("lognorm"))
                ropt_block.rroots = int(m.group("roots"))
                ropt_block.side_metrics = sm
                continue

            m = RE_MURPHYE.match(line)
            if m and ropt_current_i is not None:
                rec = get_ropt_record(ropt_current_i)
                rec.murphyE = float(m.group("murphyE"))
                rec.murphy_side = int(m.group("side"))
                rec.murphy_Bf = float(m.group("Bf"))
                rec.murphy_Bg = float(m.group("Bg"))
                rec.murphy_area = float(m.group("area"))
                continue

    # close any pending block
    if ropt_mode:
        close_ropt_block()
    else:
        close_polyselect_block()

    return degree_arg, records


def reexport_logs(records: Dict[int, Record], path: str):
    with open(path, "w") as f:
        for record in records.values():
            record.write(f)


def write_csv(
    out_path: str, degree_arg: Optional[int], records: Dict[int, Record]
) -> None:
    header, rows = finalize_rows(records)
    for r in rows:
        r["degree_arg"] = degree_arg

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Parse cado-nfs polyselect or polyselect_ropt logfile into CSV indexed by a dummy counter (idx)."
    )
    ap.add_argument("logfile", help="Path to polyselect(.log) or polyselect_ropt(.log)")
    ap.add_argument(
        "-o", "--out", default=None, help="Output CSV path (default: <logfile>.csv)"
    )

    out = args.out or (args.logfile + ".csv")
    degree_arg, records = parse_log(args.logfile)
    write_csv(out, degree_arg, records)
    print(out)
