import struct
from typing import BinaryIO, Iterator, Optional, Tuple

_U32 = struct.Struct("<I")


def read_u32(f: BinaryIO) -> Optional[int]:
    b = f.read(4)
    if not b:
        return None
    if len(b) != 4:
        raise EOFError("truncated 32-bit integer at end of file")
    return _U32.unpack(b)[0]


def iter_rows_bin_matrix(path: str) -> Iterator[Tuple[int, tuple[int, ...]]]:
    with open(path, "rb") as f:
        row_idx = 0
        while True:
            nentries = read_u32(f)
            if nentries is None:
                break

            buf = f.read(4 * nentries)
            if len(buf) != 4 * nentries:
                raise EOFError(f"truncated row {row_idx}: expected {nentries} entries")

            yield row_idx, struct.unpack(f"<{nentries}I", buf)
            row_idx += 1


def parse_companion_file(path: str):
    row_idx = 0
    with open(path, "rb") as f:
        while True:
            n = read_u32(f)
            if n is None:
                break
            yield row_idx, n


def compute_shape_and_density(path: str):
    # compute the density using the rows, then the columns, then checks if it's equal
    _path_matrix = path + ".bin"
    path_row_file = path + ".rw.bin"
    path_col_file = path + ".cw.bin"
    counter_ones_row = 0
    counter_rows = 0
    for _, row_weight in parse_companion_file(path_row_file):
        counter_ones_row += row_weight
        counter_rows += 1
    density_per_row = counter_ones_row / counter_rows
    counter_ones_col = 0
    counter_cols = 0
    for _, col_weight in parse_companion_file(path_col_file):
        counter_ones_col += col_weight
        counter_cols += 1
    assert counter_ones_col == counter_ones_row
    return counter_rows, counter_cols, density_per_row


if __name__ == "__main__":
    print(compute_shape_and_density("/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/benches/full_runs_small_moduli/data/105/05_filtering/matrix"))
    print(compute_shape_and_density("/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/benches/full_runs_small_moduli/data/105/06_linalg/random_matrix"))
    print(compute_shape_and_density("/home/nicolas/kleptomaniak/inria_kleptomaniac/rsa_estimator/src/benches/full_runs_small_moduli/data/105_baseline/linalg/random_matrix"))
