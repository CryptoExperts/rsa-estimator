import json
import logging
import re
import struct

from rsa_estimator.cado.commands import krylov, mf_scan2, random_matrix
from rsa_estimator.parsing.parse_krylov import parse_log_krylov
from .config_pipeline import load_config_for_runners


LOGGER = logging.getLogger("__name__")


def read_matrix_properties(config):
    path_info_rows = config.path_folder_filtering / "matrix.rw.bin"
    size_rows = path_info_rows.stat().st_size
    num_rows = size_rows // 4  # the weight of each column is stored on a 32-bit integer

    path_info_columns = config.path_folder_filtering / "matrix.cw.bin"
    size_cols = path_info_columns.stat().st_size
    num_cols = size_cols // 4  # the weight of each column is stored on a 32-bit integer

    shape = (num_rows, num_cols)

    # average the number of ones each row
    with open(path_info_rows, "rb") as f:
        density = 0
        while chunk := f.read(4):
            density += struct.unpack("<I", chunk)[0]

    density /= num_rows
    return shape, density


def compute_block_properties(config, shape, density):
    regexp = re.compile(r"(\d+)x(\d+)")
    m = regexp.match(config.grid_thread)
    if m is None:
        raise ValueError(f"Could not parse grid_thread: {config.grid_thread}")
    num_blocks_rows = int(m.group(1))
    num_blocks_cols = int(m.group(2))
    LOGGER.info(f"Grid parsed:{(num_blocks_rows, num_blocks_cols)}")

    shape_blocks = (shape[0] // num_blocks_rows, shape[1] // num_blocks_cols)
    density_block = density / num_blocks_cols

    return shape_blocks, density_block


def generate_random_block(config, shape_block, density_block):
    density_block = 1
    args = config.cado_configs.config_linalg.compile_random_matrix_command(
        density_block, config.path_random_matrix
    )
    random_matrix(shape_block, args)
    # now generate the companiion fils (.cw.bin and .rw.bin)
    args_mfscan = config.cado_configs.config_linalg.compile_mfscan2_command(
        config.path_random_matrix
    )
    mf_scan2(args_mfscan)


def run_one_iteration_of_krylov_on_one_block(config):
    args_krylov = config.cado_configs.config_linalg.compile_krylov_command(
        config.path_random_matrix, "1x1"
    )
    krylov(config.path_log_krylov, args_krylov)
    try:
        data = parse_log_krylov(config.path_log_krylov)
    except ValueError:
        LOGGER.critical(f"Cannot parse the log file at {config.path_log_krylov}")
    LOGGER.info(f"One iteration of Krylov took {data['total_time']} seconds")
    with open(config.path_result_krylov, "w") as f:
        json.dump(data, f)



def runner():
    config = load_config_for_runners()
    assert config.path_matrix_bin.exists()
    shape, density = read_matrix_properties(config)
    shape_block, density_block = compute_block_properties(config, shape, density)
    generate_random_block(config, shape_block, density_block)
    run_one_iteration_of_krylov_on_one_block(config)
