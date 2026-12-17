from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from rsa_estimator.config import ConfigLas
from rsa_estimator.pipeline import one_sided_las


@pytest.mark.parametrize("lim1", [2_100_000_000, 1 << 30, (1 << 30) - 1])
def test_preparation_accepts_empty_batch_product_and_reuses_cache(
    tmp_path, monkeypatch, lim1
):
    config, cache, prepare, measure = setup_preparation(tmp_path, monkeypatch, lim1)
    one_sided_las.run_one_sided_las_on_block(config, 100, 200)
    assert (cache / "batch0").is_file()
    assert (cache / "batch1").exists() == (lim1 < (1 << 30))
    assert (cache / "ready.json").is_file()
    assert prepare.call_count == 3
    one_sided_las.run_one_sided_las_on_block(config, 100, 200)
    assert prepare.call_count == 3
    assert measure.call_count == 2
    _, las_args, _, run_dir, _ = measure.call_args.args
    prefix_flag = las_args.index("-batch-print-survivors")
    size_flag = las_args.index("-batch-print-survivors-filesize")
    assert las_args[prefix_flag + 1] == str(run_dir / "survivors/surv")
    assert las_args[size_flag + 1] == "10000000"


def test_missing_required_product_reports_filename_and_does_not_run_benchmark(
    tmp_path, monkeypatch
):
    config, cache, prepare, measure = setup_preparation(tmp_path, monkeypatch, 100)
    original = prepare.side_effect

    def missing_batch1(*args, **kwargs):
        original(*args, **kwargs)
        (cache / "batch1").unlink(missing_ok=True)

    prepare.side_effect = missing_batch1
    with pytest.raises(ValueError, match=r"missing required cache products.*: batch1$"):
        one_sided_las.run_one_sided_las_on_block(config, 100, 200)
    assert not (cache / "ready.json").exists()
    measure.assert_not_called()


def setup_preparation(tmp_path, monkeypatch, lim1):
    settings = ConfigLas(
        {
            "lim0": 0,
            "lim1": lim1,
            "lpb0": 36,
            "lpb1": 37,
            "mfb0": 250,
            "mfb1": 74,
            "batchlpb0": 31,
            "batchlpb1": 30,
            "batchmfb0": 72,
            "batchmfb1": 74,
            "A": 33,
        }
    )
    config = SimpleNamespace(
        cado_configs=SimpleNamespace(config_las=settings),
        path_folder_las=tmp_path / "04_las",
        path_forged_poly=tmp_path / "forged.poly",
        path_manifest_las=tmp_path / "las.manifest",
        n_special_q=8,
    )
    cache = config.path_folder_las / "one_sided/cache/test"
    monkeypatch.setattr(one_sided_las, "get_cado_build_dir", lambda: tmp_path)
    monkeypatch.setattr(one_sided_las, "_cache_identity", lambda *_: "test")

    def prepare(command, *args, **kwargs):
        if command == "sieve/ecm/precompbatch":
            (cache / "batch0").touch()
            if lim1 < (1 << 30):
                (cache / "batch1").touch()
        elif command == "sieve/makefb":
            (cache / "factor_base.fb1.gz").touch()
        elif command == "sieve/las":
            (cache / "factor_base.fbc").touch()

    preparation = Mock(side_effect=prepare)
    monkeypatch.setattr(one_sided_las, "run_cado", preparation)
    measure = Mock(return_value=({"cpu_time": 1}, [], {}))
    monkeypatch.setattr(one_sided_las, "_measure_pipeline", measure)
    monkeypatch.setattr(
        one_sided_las, "parse_one_sided_results", lambda *_: {"n_special_q": 8}
    )
    return config, cache, preparation, measure
