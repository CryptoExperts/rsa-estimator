def estimate_time_linalg(time_krylov, m, n,  nrows):
    return (1 + n // m + 64 // n ) * time_krylov * nrows
