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


def _candidate_source_dirs(build_dir: Path) -> list[Path]:
    build_dir = build_dir.resolve()
    source_dirs = [build_dir.parent, build_dir.parent.parent]
    cache = build_dir / "CMakeCache.txt"
    if cache.is_file():
        for line in cache.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("CMAKE_HOME_DIRECTORY:INTERNAL="):
                source_dirs.insert(0, Path(line.split("=", 1)[1].strip()))
                break
    return source_dirs


def get_cado_source_dir(build_dir: Path | None = None) -> Path | None:
    if build_dir is None:
        try:
            build_dir = get_cado_build_dir()
        except (RuntimeError, FileNotFoundError):
            return None
    for source_dir in _candidate_source_dirs(build_dir):
        if (source_dir / "parameters" / "factor").is_dir():
            return source_dir
    return None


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

    for source_dir in _candidate_source_dirs(build_dir):
        path = source_dir / "parameters" / "factor" / filename
        if path.is_file():
            return path

    raise FileNotFoundError(
        f"Could not find {filename} in the CADO-NFS source checkout for {build_dir}. "
        "Set PATH_CADO_PARAMETERS to the directory containing the parameter file."
    )
