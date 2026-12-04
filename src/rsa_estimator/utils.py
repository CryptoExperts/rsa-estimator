import hashlib
import random

from Crypto.Util.number import getPrime


def create_random_rsa_modulus(bitsize_N, *, exact_bits=False, seed=None):
    if (
        not isinstance(bitsize_N, int)
        or isinstance(bitsize_N, bool)
        or bitsize_N < 8
    ):
        raise ValueError("modulus_bits must be an integer of at least 8")
    if seed is None:
        seed = int.from_bytes(
            hashlib.sha256(
                f"rsa_estimator:{bitsize_N}:{int(exact_bits)}".encode()
            ).digest(),
            "big",
        )
    rng = random.Random(seed)
    b0 = bitsize_N // 2
    b1 = bitsize_N - b0
    while True:
        p = getPrime(b0, randfunc=rng.randbytes)
        q = getPrime(b1, randfunc=rng.randbytes)
        modulus = p * q
        if p != q and (not exact_bits or modulus.bit_length() == bitsize_N):
            return modulus
