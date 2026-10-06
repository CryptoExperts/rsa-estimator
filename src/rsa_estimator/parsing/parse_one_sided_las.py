"""Count final finishbatch relations, including processed q tasks with no yield."""

from collections import Counter
import re

_TASK = re.compile(r"side-(\d+)\s+q=(\d+)(?:=[\d*]+)?;?\s+rho=(\d+)")
_RELATION = re.compile(r"^-?\d+,\d+:[0-9a-fA-F,]*:[0-9a-fA-F,]*$")
_DISCARDED = re.compile(r"^# Discarded (\d+) special-q's")
_SUMMARY = re.compile(r"^# Average .* for (\d+) special-q's")


def parse_one_sided_results(las_log, relation_files):
    tasks = []
    expected = None
    discarded = 0
    with open(las_log) as file:
        for line in file:
            if line.startswith("# Time for "):
                match = _TASK.search(line)
                if not match:
                    raise ValueError(f"Cannot parse LAS task: {line.rstrip()}")
                tasks.append(tuple(map(int, match.groups())))
            match = _DISCARDED.match(line)
            if match:
                discarded = int(match[1])
            match = _SUMMARY.match(line)
            if match:
                expected = int(match[1])
    if not tasks:
        raise ValueError("One-sided LAS did not report any processed special-q tasks")
    if expected is not None and expected != len(tasks) + discarded:
        raise ValueError("LAS processed-task count does not match its per-q records")
    if len(set(tasks)) != len(tasks):
        raise ValueError(
            "Repeated special-q tasks cannot be attributed individually in finishbatch output"
        )
    counts = Counter()
    known = set(tasks)
    for path in relation_files:
        task = None
        with open(path) as file:
            for line in file:
                line = line.strip()
                if not line:
                    continue
                if line.startswith("#"):
                    match = _TASK.fullmatch(line.removeprefix("#").strip())
                    if match:
                        task = tuple(map(int, match.groups()))
                        if task not in known:
                            raise ValueError(
                                f"Unknown finishbatch special-q task in {path}: {task}"
                            )
                    continue
                if task is None or not _RELATION.fullmatch(line):
                    raise ValueError(f"Invalid finishbatch relation in {path}: {line}")
                counts[task] += 1
    relations = [counts[task] for task in tasks]
    total = sum(relations)
    return {
        "total_relations": total,
        "n_special_q": len(tasks),
        "avg_relations": total / len(tasks),
        "relations_details": {
            "relations": relations,
            "special_q": [dict(zip(("side", "q", "rho"), task)) for task in tasks],
        },
    }
