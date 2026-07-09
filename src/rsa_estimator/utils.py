import galois


def create_random_rsa_modulus(bitsize_N):
    p = galois.random_prime(bitsize_N // 2)
    q = galois.random_prime(bitsize_N // 2)
    return p * q
