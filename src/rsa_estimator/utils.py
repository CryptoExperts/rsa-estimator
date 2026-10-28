import galois


def create_random_rsa_modulus(bitsize_N, *, exact_bits=False):
    if exact_bits:
        from Crypto.Util.number import getPrime

        if (
            not isinstance(bitsize_N, int)
            or isinstance(bitsize_N, bool)
            or bitsize_N < 8
        ):
            raise ValueError("modulus_bits must be an integer of at least 8")
        while True:
            p = getPrime(bitsize_N // 2)
            q = getPrime(bitsize_N - bitsize_N // 2)
            modulus = p * q
            if p != q and modulus.bit_length() == bitsize_N:
                return modulus
    p = galois.random_prime(bitsize_N // 2)
    q = galois.random_prime(bitsize_N // 2)
    return p * q
