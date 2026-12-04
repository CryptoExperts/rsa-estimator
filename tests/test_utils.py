import pytest

from rsa_estimator.utils import create_random_rsa_modulus


@pytest.mark.parametrize("bits", [32, 33, 64])
def test_exact_modulus_size(bits):
    for _ in range(3):
        assert create_random_rsa_modulus(bits, exact_bits=True).bit_length() == bits
