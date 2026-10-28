import json
from types import SimpleNamespace

from rsa_estimator.pipeline.manifest import Manifest, update_manifest


def test_update_removes_legacy_file_tracking_and_preserves_results(tmp_path):
    path = tmp_path / "las.manifest"
    path.write_text(json.dumps({"created_files": ["old.las"], "total_relations": 123}))
    config = SimpleNamespace(path_manifest_las=path)
    update_manifest(config, "las", dict={"timings": 4})
    assert json.loads(path.read_text()) == {"total_relations": 123, "timings": 4}


def test_new_manifest_needs_no_file_list(tmp_path):
    path = tmp_path / "new.manifest"
    Manifest("las", path, {"total_relations": 123}).dump()
    assert json.loads(path.read_text()) == {"total_relations": 123}
