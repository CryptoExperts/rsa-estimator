import re

from pandas.core._numba.executor import generate_apply_looper

def generate_regexp_for_step(step):
   return re.compile(rf"Timings for {step}: \(cpu\) ([\d.]+)")


def parse_log_bwc(path):
    with open(path, "r") as f:
        lines = f.read()

    steps = ["prep", "secure", "krylov", "acollect", "lingen_b64", "mksol", "gather"]
    timings = {}
    for step in steps:
        re_step = generate_regexp_for_step(step)
        m = re_step.search(lines)
        if m is None:
            raise ValueError(f"Unable to parse the step {step} in the file {path}")
        timings[step] = float(m.group(1))
    return timings
