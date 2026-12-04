from array import array
import logging
import math
import os
import pathlib
import re
import shutil
import socket

from rsa_estimator.cado.commands import dispatch, krylov, mf_scan2, random_matrix
from rsa_estimator.cado.paths import get_cado_source_dir
from rsa_estimator.logging import logged_step
from rsa_estimator.parsing.parse_krylov import parse_log_krylov
from rsa_estimator.pipeline.filtering import local_replay_dir
from rsa_estimator.pipeline.las import detect_physical_cores
from rsa_estimator.time.estimation_linalg import project_bwc_linalg

from .config_pipeline import load_config_for_runners
from .manifest import update_manifest

LOGGER = logging.getLogger(__name__)


def _default_bwc_thr_and_binding(pcores: int) -> tuple[str, str | None]:
    """Choose a balanced RxC thread grid over physical cores and cpubinding.conf if present."""
    src = get_cado_source_dir()
    conf = (src / "parameters" / "misc" / "cpubinding.conf") if src is not None else None
    conf_str = str(conf) if conf is not None and conf.is_file() else None
    r = max(d for d in range(1, math.isqrt(pcores) + 1) if pcores % d == 0)
    return f"{r}x{pcores // r}", conf_str


def read_matrix_properties(config, *, export=True):
    size_rows = config.path_matrix_bin_rw.stat().st_size
    num_rows = size_rows // 4  # the weight of each row is stored on a 32-bit integer

    size_cols = config.path_matrix_bin_cw.stat().st_size
    num_cols = size_cols // 4  # the weight of each column is stored on a 32-bit integer

    shape = (int(num_rows * config.shrink_factor), int(num_cols * config.shrink_factor))
    LOGGER.info(
        f"Read a matrix of shape ({num_rows}, {num_cols}). Upscaled by a factor of {config.shrink_factor} to get a matrix of shape {shape} "
    )

    weights = array("I")
    weights.frombytes(config.path_matrix_bin_rw.read_bytes())
    total_weight = sum(weights)

    density = float(total_weight) / max(1, num_rows)
    LOGGER.info(f"Density read: {density} (shrunk_nnz={total_weight:,})")

    if export:
        update_manifest(
            config,
            "linalg",
            dict={"shape": shape, "density": density, "shrunk_nnz": int(total_weight)},
        )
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
    args_mfscan = config.cado_configs.config_linalg.compile_mfscan2_command(
        config.path_random_matrix
    )
    mf_scan2(args_mfscan)
    update_manifest(config, "linalg")


def benchmark_krylov_full_node(config, shape, density):
    """Benchmark full-node bwc dispatch + krylov on the shrunk replay matrix."""
    config_la = config.cado_configs.config_linalg
    nrows_full = int(shape[0])
    num_rows_shrunk = config.path_matrix_bin_rw.stat().st_size // 4
    shrunk_nnz = float(density) * num_rows_shrunk

    pcores = detect_physical_cores()
    auto_thr, auto_bind = _default_bwc_thr_and_binding(pcores)
    thr_grid = getattr(config, "krylov_thr", None) or auto_thr
    cpubinding = getattr(config, "krylov_cpubinding", None) or auto_bind

    wdir_tmp = pathlib.Path(
        f"/tmp/rsa_est_krylov_{os.getuid()}_{os.getpid()}_{config.num_digits}"
    )
    shutil.rmtree(wdir_tmp, ignore_errors=True)
    (wdir_tmp / "wdir").mkdir(parents=True, exist_ok=True)

    rdir = local_replay_dir(config)
    replay_mat = rdir / "matrix.bin"
    bench_mat = replay_mat if replay_mat.is_file() else config.path_matrix_bin
    if not bench_mat.is_file():
        raise FileNotFoundError(f"Replay matrix not found at {bench_mat}")

    m_val = int(getattr(config_la, "m", 128))
    n_val = int(getattr(config_la, "n", 64))
    common_bwc_args = [
        "prime=2",
        f"m={m_val}",
        f"n={n_val}",
        "nullspace=left",
        "ys=0..64",
        f"thr={thr_grid}",
        "balancing_options=reorder=columns",
        f"wdir={wdir_tmp / 'wdir'}",
        f"static_random_matrix={bench_mat}",
    ]
    if cpubinding:
        common_bwc_args.append(f"cpubinding={cpubinding}")

    try:
        dispatch(common_bwc_args)
        krylov(
            config.path_log_krylov,
            [*common_bwc_args, "seed=1", "start=0", "interval=16", "end=32"],
        )
    finally:
        shutil.rmtree(wdir_tmp, ignore_errors=True)
        if getattr(config, "cleanup_scratch_files", True):
            shutil.rmtree(rdir, ignore_errors=True)

    parsed = parse_log_krylov(config.path_log_krylov)
    s_per_iter = float(parsed["total_time"])
    core_s_per_b64_nz = (s_per_iter * pcores) / shrunk_nnz
    comm_overhead = float(getattr(config, "linalg_comm_overhead", 0.3))
    la_est = project_bwc_linalg(
        core_s_per_b64_nz=core_s_per_b64_nz,
        m=m_val,
        n=n_val,
        nrows=nrows_full,
        density=density,
        comm_overhead=comm_overhead,
    )

    LOGGER.info(
        "Krylov bench: %.4f s/iter (%.3f ns*pcore/nz on %d pcores); "
        "LA projection: %.1f physical core-years",
        s_per_iter,
        core_s_per_b64_nz * 1e9,
        pcores,
        la_est["total_spmv_core_years"],
    )

    bench_summary = {
        **parsed,
        "host": socket.gethostname(),
        "physical_cores": int(pcores),
        "thr_grid": thr_grid,
        "cpubinding": cpubinding,
        "bench_nnz": shrunk_nnz,
        "bench_s_per_b64_iter": s_per_iter,
        "core_s_per_b64_nz": core_s_per_b64_nz,
        "ns_core_per_b64_nz": core_s_per_b64_nz * 1e9,
        "linalg_projection": la_est,
    }
    update_manifest(config, "linalg", dict=bench_summary)
    return bench_summary


@logged_step("09_linalg", baseline=False)
def runner_linalg(num_digits=None, path_workdir_root=None, *, candidate_workdir=None):
    if candidate_workdir is None:
        config = load_config_for_runners(num_digits, path_workdir_root)
    else:
        config = load_config_for_runners(
            num_digits, path_workdir_root, candidate_workdir=candidate_workdir
        )
    assert config.path_matrix_bin_rw.exists()
    shape, density = read_matrix_properties(config)
    LOGGER.info(f"Matrix has shape {shape} and density {density}")
    benchmark_krylov_full_node(config, shape, density)
