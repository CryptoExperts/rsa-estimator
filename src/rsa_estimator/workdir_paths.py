"""Resolve saved workdir paths against the directory used to load an experiment."""

import logging
from pathlib import Path

LOGGER = logging.getLogger(__name__)


def rebase_paths(value, mappings):
    """Replace path prefixes, preserving Path/string types and external paths."""
    if isinstance(value, (str, Path)):
        path = Path(value)
        if not path.is_absolute():
            return value
        for old, new in mappings:
            try:
                relocated = new / path.relative_to(old)
            except ValueError:
                continue
            return str(relocated) if isinstance(value, str) else relocated
        return value
    if isinstance(value, dict):
        return {key: rebase_paths(item, mappings) for key, item in value.items()}
    if isinstance(value, list):
        return [rebase_paths(item, mappings) for item in value]
    if isinstance(value, tuple):
        return tuple(rebase_paths(item, mappings) for item in value)
    return value


def rebase_config(config, workdir=None, *, mappings=None):
    """Relocate a loaded object in memory; never call setters or serialize it."""
    if mappings is None:
        if not hasattr(config, "workdir") or workdir is None:
            return config
        old = Path(config.workdir)
        if old == Path(workdir):
            vars(config).pop("_workdir_rebase", None)
            return config
        new = Path(workdir).absolute()
        mappings = [(old, new)]
        # Candidate configs reference both their own outputs and shared inputs.
        # Handle the flat layout and the older candidate_runs/<name>/<digits>.
        for marker in ("run_candidates", "candidate_runs"):
            if marker in old.parts and marker in new.parts:
                old_shared = Path(*old.parts[: old.parts.index(marker)])
                new_shared = Path(*new.parts[: new.parts.index(marker)])
                mappings.extend(
                    [
                        (old_shared, new_shared),
                        (old_shared.parent, new_shared.parent),
                    ]
                )
                break
        else:
            mappings.append((old.parent, new.parent))
    mappings = sorted(
        ((old, new) for old, new in mappings if old != new),
        key=lambda pair: len(pair[0].parts),
        reverse=True,
    )
    if not mappings:
        # Keep unchanged configs identical, including their candidate-cache hash.
        vars(config).pop("_workdir_rebase", None)
        return config
    for name, value in list(vars(config).items()):
        if name != "_workdir_rebase":
            setattr(config, name, rebase_paths(value, mappings))
    config._workdir_rebase = mappings
    if any(old != new for old, new in mappings):
        LOGGER.debug("Using relocated workdir paths: %s", mappings)
    return config


def rebase_saved_paths(config, value):
    return rebase_paths(value, getattr(config, "_workdir_rebase", ()))
