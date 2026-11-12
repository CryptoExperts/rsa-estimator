"""Remove dedicated log directories without removing experimental inputs/results."""

import os
import shutil
from pathlib import Path

LOG_DIRECTORIES = frozenset(("logs", "logs_cado_stdout", "logs_cado_stderr"))


def clean_logs(workdir):
    """Include candidate and one-sided run logs; never follow directory symlinks."""
    workdir = Path(workdir)
    if not workdir.exists():
        return 0
    removed = 0

    def raise_error(error):
        raise error

    for parent, directories, _ in os.walk(
        workdir, onerror=raise_error, followlinks=False
    ):
        for name in list(directories):
            if name not in LOG_DIRECTORIES:
                continue
            path = Path(parent) / name
            if path.is_symlink():
                path.unlink()
            else:
                shutil.rmtree(path)
            directories.remove(name)
            removed += 1
    return removed
