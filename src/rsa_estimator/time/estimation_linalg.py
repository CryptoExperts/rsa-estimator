from .estimation_las import SECONDS_PER_CORE_YEAR


def estimate_time_linalg(time_krylov, m, n, nrows, comm_overhead: float = 0.0):
    """Project total Wiedemann SpMV time from one b64 Krylov iteration."""
    return (
        (1.0 + float(comm_overhead))
        * (nrows / 64.0)
        * (1.0 + n / m + 64.0 / n)
        * time_krylov
    )


def project_bwc_linalg(
    core_s_per_b64_nz: float,
    m: int,
    n: int,
    nrows: int,
    density: float,
    comm_overhead: float = 0.3,
) -> dict:
    """Project block-Wiedemann krylov + Horner mksol cost in physical core-years."""
    nnz_full = float(nrows) * float(density)
    iters_krylov = float(nrows) * (1.0 / m + 1.0 / n)
    iters_mksol = float(nrows) / float(n)
    b64_krylov = iters_krylov * (float(n) / 64.0)
    b64_mksol = iters_mksol * 1.0  # Horner evaluation over 64 solution columns
    b64_total = b64_krylov + b64_mksol

    krylov_core_s = b64_krylov * nnz_full * core_s_per_b64_nz
    mksol_core_s = b64_mksol * nnz_full * core_s_per_b64_nz
    spmv_core_s = krylov_core_s + mksol_core_s
    spmv_cy = spmv_core_s / SECONDS_PER_CORE_YEAR
    return {
        "nnz_full": nnz_full,
        "iters_krylov": iters_krylov,
        "iters_mksol": iters_mksol,
        "b64_spmv_equiv_total": b64_total,
        "krylov_spmv_core_years": krylov_core_s / SECONDS_PER_CORE_YEAR,
        "mksol_spmv_core_years": mksol_core_s / SECONDS_PER_CORE_YEAR,
        "total_spmv_core_years": spmv_cy,
        "comm_overhead": float(comm_overhead),
        "total_core_years": spmv_cy * (1.0 + float(comm_overhead)),
    }
