import logging

from rsa_estimator.cado.commands import score
from rsa_estimator.cado.paths import get_cado_build_dir

LOGGER = logging.getLogger(__name__)


def test_cado_build_dir_exists():
    assert get_cado_build_dir().exists()


def test_score():
    path_poly = (
        get_cado_build_dir().parent.parent / "parameters" / "polynomials" / "c150.poly"
    )
    print(path_poly)
    score(path_poly)
