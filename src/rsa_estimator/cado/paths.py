import os
from pathlib import Path


def get_cado_build_dir() -> Path:
    value = os.environ.get("CADO_BUILD_DIR")
    if value is None:
        raise RuntimeError("CADO_BUILD_DIR is not set")

    path = Path(value).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(path)

    return path
