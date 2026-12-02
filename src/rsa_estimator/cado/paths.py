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


def get_cado_parameter_file(build_dir: Path, num_digits: int) -> Path:
    filename = f"params.c{num_digits}"
    override = os.environ.get("PATH_CADO_PARAMETERS")
    if override is not None:
        path = Path(override) / filename
        if not path.is_file():
            raise FileNotFoundError(
                f"Parameter file from PATH_CADO_PARAMETERS not found: {path}"
            )
        return path

    build_dir = build_dir.resolve()
    source_dirs = [build_dir.parent, build_dir.parent.parent]
    cache = build_dir / "CMakeCache.txt"
    if cache.is_file():
        for line in cache.read_text(encoding="utf-8").splitlines():
            if line.startswith("CMAKE_HOME_DIRECTORY:INTERNAL="):
                source_dirs.insert(0, Path(line.split("=", 1)[1]))
                break

    for source_dir in source_dirs:
        path = source_dir / "parameters" / "factor" / filename
        if path.is_file():
            return path

    raise FileNotFoundError(
        f"Could not find {filename} in the CADO-NFS source checkout for {build_dir}. "
        "Set PATH_CADO_PARAMETERS to the directory containing the parameter file."
    )
