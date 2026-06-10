import galois



def _check_prime_and_degree(p, d):
    if not galois.is_prime(p):
        raise ValueError("p must be prime")

    if d < 1:
        raise ValueError("d must be at least 1")
