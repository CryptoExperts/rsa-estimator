import json
import logging

LOGGER = logging.getLogger(__name__)


class Manifest:
    def __init__(self, label, path, dict=None):
        self.label = label
        self.path = path
        self.dict = {} if dict is None else dict

    @classmethod
    def load(cls, label, path):
        with open(path, "r") as f:
            dict = json.load(f)
        dict.pop("created_files", None)
        return Manifest(label, path, dict)

    def dump(self):
        self.dict.pop("created_files", None)
        with open(self.path, "w") as f:
            json.dump(self.dict, f, indent=4)

    def add(self, dict):
        self.dict.update(dict)


def update_manifest(config, label, dict=None):
    if dict is None:
        dict = {}
    attr = f"path_manifest_{label}"
    assert hasattr(config, attr)
    if getattr(config, attr).exists():
        LOGGER.debug(f"Updating the manifest for {label} step")
        manifest = Manifest.load(label, getattr(config, attr))
    else:
        LOGGER.debug(f"Creating the manifest for {label} step")
        manifest = Manifest(label, getattr(config, attr))
    manifest.add(dict)
    manifest.dump()
