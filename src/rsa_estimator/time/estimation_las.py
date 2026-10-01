from numpy import log
from scipy.special import expi


def estimate_total_time_las(cpu_time, n_sq_sieved, q0, q1):
    return cpu_time * prime_count(q0, q1) / n_sq_sieved


# utils function of prime counting
def prime_count(a, b):
    return expi(log(b)) - expi(log(a))
