import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from rsa_estimator.pipeline import forging, pipeline
from rsa_estimator.utils import create_random_rsa_modulus

PROSPECTIVE = Path(__file__).resolve().parents[1] / "src/benches/prospective/RSA_1024"
PROSPECTIVE_960 = Path(__file__).resolve().parents[1] / "src/benches/prospective/RSA_960"


def setup_prospective(tmp_path, monkeypatch):
    cado = tmp_path / "cado"
    cado.mkdir()
    monkeypatch.setenv("CADO_BUILD_DIR", str(cado))
    monkeypatch.setenv("PATH_CONFIGS", str(PROSPECTIVE / "configs"))
    monkeypatch.setenv(
        "PATH_CADO_PARAMETERS", str(PROSPECTIVE / "reference_parameters")
    )
    monkeypatch.delenv("PATH_CADO_POLYNOMIALS", raising=False)
    config = pipeline.setup_pipeline(308, path_workdir_root_override=tmp_path / "work")
    assert config.num_digits == 308
    assert config.modulus_bits == 1024
    assert not hasattr(config, "path_cado_polynomial")
    assert config.path_cado_parameters.name == "params.c308"
    assert config.cado_configs.config_las.qmax == 400000000000
    assert config.path_report.parent.exists()
    return config


def test_forging_without_reference_uses_highest_murphy_e(tmp_path, monkeypatch):
    config = setup_prospective(tmp_path, monkeypatch)
    config.path_estimation_alpha.write_text(json.dumps({"estimation_alpha": -8}))
    config.path_estimation_lognorm.write_text(json.dumps({"estimation_lognorm": 80}))
    monkeypatch.setattr(forging, "load_config_for_runners", lambda *_: config)
    monkeypatch.setattr(forging, "load_csv_polyselect", lambda *_: None)
    monkeypatch.setattr(forging, "estimate_skewness", lambda *_: 1)
    monkeypatch.setattr(forging, "get_quantile_coeffs", lambda *_: ([1] * 7, [1, 1]))
    forge = Mock(return_value=5)
    monkeypatch.setattr(forging, "forge_one_polynomial", forge)
    load = Mock(
        return_value=SimpleNamespace(
            compute_score=lambda: None,
            stats=SimpleNamespace(lognorm=80, alpha=-8, E=72),
        )
    )
    monkeypatch.setattr(forging, "import_from_cado_file", load)
    forging.runner_forge.__wrapped__(308, tmp_path / "work")
    assert forge.call_args.args[-2] is None  # No target Murphy E.
    load.assert_called_once_with(config.path_forged_poly)
    assert json.loads(config.path_manifest_forging.read_text())["n_candidates"] == 5


@pytest.mark.parametrize("bits", [32, 33, 64])
def test_exact_modulus_size(bits):
    for _ in range(3):
        assert create_random_rsa_modulus(bits, exact_bits=True).bit_length() == bits


def test_prospective_setup_needs_no_reference(tmp_path, monkeypatch):
    setup_prospective(tmp_path, monkeypatch)


def test_prospective_960_setup(tmp_path, monkeypatch):
    cado = tmp_path / "cado"
    cado.mkdir()
    monkeypatch.setenv("CADO_BUILD_DIR", str(cado))
    monkeypatch.setenv("PATH_CONFIGS", str(PROSPECTIVE_960 / "configs"))
    monkeypatch.setenv(
        "PATH_CADO_PARAMETERS", str(PROSPECTIVE_960 / "reference_parameters")
    )
    monkeypatch.delenv("PATH_CADO_POLYNOMIALS", raising=False)
    config = pipeline.setup_pipeline(289, path_workdir_root_override=tmp_path / "work")
    assert config.num_digits == 289
    assert config.modulus_bits == 960
    assert not hasattr(config, "path_cado_polynomial")
    assert config.path_cado_parameters.name == "params.c289"
    assert config.cado_configs.config_las.qmax == 130000000000
