from rsa_estimator.cado.paths import get_cado_build_dir
from rsa_estimator.polynomial import import_from_cado_file


def test_import_poly():
    path_poly = (
        get_cado_build_dir().parent.parent / "parameters" / "polynomials" / "c150.poly"
    )
    poly = import_from_cado_file(path_poly)
    poly.compute_score()
    assert poly.stats.lognorm == 45.32
