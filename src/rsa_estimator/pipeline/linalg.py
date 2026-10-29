import logging
import re
import struct

from rsa_estimator.cado.commands import krylov, mf_scan2, random_matrix
from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_krylov import parse_log_krylov

from .config_pipeline import load_config_for_runners
from .manifest import update_manifest

LOGGER = logging.getLogger(__name__)


def read_matrix_properties(config, *, export=True):
    size_rows = config.path_matrix_bin_rw.stat().st_size
    num_rows = size_rows // 4  # the weight of each column is stored on a 32-bit integer

    size_cols = config.path_matrix_bin_cw.stat().st_size
    num_cols = size_cols // 4  # the weight of each column is stored on a 32-bit integer

    shape = (num_rows * config.shrink_factor, num_cols * config.shrink_factor)
    LOGGER.info(
        f"Read a matrix of shape ({num_rows}, {num_cols}). Upscaled by a factor of {config.shrink_factor} to get a matrix of shape {shape} "
    )

    # average the number of ones each row
    with open(config.path_matrix_bin_rw, "rb") as f:
        density = 0
        while chunk := f.read(4):
            density += struct.unpack("<I", chunk)[0]

    density /= num_rows
    LOGGER.info(f"Density read: {density} ")

    if export:
        update_manifest(config, "linalg", dict={"shape": shape, "density": density})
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
    update_manifest(
        config,
        "linalg",
        dict={"shape_block": shape_blocks, "density_block": density_block},
    )
    return shape_blocks, density_block


def generate_random_block(config, shape_block, density_block):
    args = config.cado_configs.config_linalg.compile_random_matrix_command(
        shape_block[0], shape_block[1], density_block, config.path_random_matrix
    )
    random_matrix(args)
    # now generate the companiion fils (.cw.bin and .rw.bin)
    args_mfscan = config.cado_configs.config_linalg.compile_mfscan2_command(
        config.path_random_matrix
    )
    mf_scan2(args_mfscan)
    update_manifest(config, "linalg")


def run_one_iteration_of_krylov_on_one_block(config):
    args_krylov = config.cado_configs.config_linalg.compile_krylov_command(
        config.path_random_matrix, "1x1"
    )
    krylov(config.path_log_krylov, args_krylov)
    try:
        data = parse_log_krylov(config.path_log_krylov)
    except ValueError:
        LOGGER.error(f"Cannot parse the log file at {config.path_log_krylov}")
        raise
    LOGGER.info(f"One iteration of Krylov took {data['total_time']} seconds")
    update_manifest(config, "linalg", dict=data)


@logged_step("09_linalg", baseline=False)
def runner_linalg(num_digits=None, path_workdir_root=None, *, candidate_workdir=None):
    if candidate_workdir is None:
        config = load_config_for_runners(num_digits, path_workdir_root)
    else:
        config = load_config_for_runners(
            num_digits, path_workdir_root, candidate_workdir=candidate_workdir
        )
    assert config.path_matrix_bin.exists()
    shape, density = read_matrix_properties(config)
    LOGGER.info(f"Matrix has shape {shape} and density {density}")
    shape_block, density_block = compute_block_properties(config, shape, density)
    generate_random_block(config, shape_block, density_block)
    run_one_iteration_of_krylov_on_one_block(config)
