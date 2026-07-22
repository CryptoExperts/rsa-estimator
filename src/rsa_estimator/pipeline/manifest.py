import json
import pathlib
import logging

LOGGER = logging.getLogger(__name__)

class Manifest:
    def __init__(self, label, path, dict={}):
        self.label = label
        self.path = path
        self.dict = dict

    @classmethod
    def load(cls, label, path):
        with open(path, "r") as f:
            dict = json.load(f)
        if "created_files" in dict:
            dict["created_files"] = set([pathlib.Path(x) for x in dict["created_files"]])
        return Manifest(label, path, dict)


    def dump(self):
        self.dict["created_files"] = [str(x) for x in self.dict["created_files"]] #to have JSON-seriazibility
        with open(self.path, "w") as f:
            json.dump(self.dict, f, indent=4)

    def add(self, dict):
        self.dict.update(dict)

    def add_created_files(self, files):
        if "created_files" not in self.dict:
            self.dict["created_files"] = set(files)
        else:
            for file in files:
                self.dict["created_files"].add(file)



def update_manifest(config, label, files=[], dict={}):
    attr = f"path_manifest_{label}"
    assert hasattr(config, attr)
    LOGGER.debug(f"Path of the manifest: {getattr(config, attr)}")
    if getattr(config, attr).exists():
        LOGGER.debug(f"Updating the manifest for {label} step")
        manifest = Manifest.load(label, getattr(config, attr))
    else:
        LOGGER.debug(f"Creating the manifest for {label} step")
        manifest = Manifest(label, getattr(config, attr))
    manifest.add_created_files(files)
    manifest.add(dict)
    manifest.dump()
