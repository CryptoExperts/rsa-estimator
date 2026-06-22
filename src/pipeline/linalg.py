import logging
import struct

from bin_wrappers import krylov

LOGGER_LINALG = logging.getLogger("rsa_estimator.pipeline.linalg")


def read_matrix_properties(config):
    path_info_rows = config.path_folder_linalg / "matrix.rw.bin"
    size = path_info_rows.stat.st_size
    num_rows = size // 4  # the weight of each column is stored on a 32-bit integer

    path_info_columns = config.path_folder_linalg / "matrix.cw.bin"
    size = path_info_columns.stat.st_size
    num_cols = size // 4  # the weight of each column is stored on a 32-bit integer

    shape = (num_rows, num_cols)

    # average the number of ones each row
    with open(path_info_rows, "rb") as f:
        density = 0
        while chunk := f.read(4):
            density += struct.unpack("<I", chunk)[0]

    density /= num_rows
    return shape, density


def compute_block_properties(config, shape, density):
    # TODO
    return shape, density


def generate_random_block(config, shape_block, density_block):
    # TODO
    return shape_block, density_block


def run_one_iteration_of_krylov_on_one_block(config):
    args_krylov = config.cado_configs.config_linalg.compile_krylov_command(
        config.path_matrix_bin, "1x1"
    )
    krylov(config.path_log_krylov, args_krylov)
