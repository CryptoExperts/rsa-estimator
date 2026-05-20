import logging

from bin_wrappers import fake_rels, freerel, merge, purge

LOGGER_LINALG = logging.getLogger("rsa_estimator.pipeline.linalg")


def build_fake_rels(
    configs_holder,
    path_polynomial,
    path_renumber_file,
    path_sample_file,
    t,
    shrink_factor,
):
    args_freerel = configs_holder.config_las.compile_command_freerel(
        path_polynomial, path_renumber_file, t
    )

    freerel(args_freerel)

    LOGGER_LINALG.info(f"Renumber table stored in {path_renumber_file}")

    args_fake_rels_side_0, args_fake_rels_side_1 = (
        configs_holder.compile_commands_fake_rels(
            path_polynomial, path_renumber_file, path_sample_file, t, shrink_factor
        )
    )

    fake_rels(str(path_sample_file) + ".side0", args_fake_rels_side_0)
    fake_rels(str(path_sample_file) + ".side1", args_fake_rels_side_1)

    # count the total number of fake relations we got
    nrels = 0
    for side in [0, 1]:
        filename = f"{path_sample_file}.side{side}"
        with open(filename) as f:
            nrels += sum(1 for line in f if not line.startswith("#"))

    return nrels


def run_purge(
    config_filter,
    path_purged_file,
    path_sample_file,
    path_log_purge,
    nrels,
    keep,
    t,
    shrink_factor,
):
    nprimes = int(config_filter.compute_nprimes(shrink_factor))
    # col-min-index (cmi)
    cmi = nprimes // 2
    # col-max-index = nprimes
    args_purge = config_filter.compile_purge_command(
        path_purged_file, path_sample_file, nrels, cmi, nprimes, t
    )

    purge(path_log_purge, args_purge)

    with open(path_log_purge) as f:
        if any("number of rows < number of columns + keep" in line for line in f):
            LOGGER_LINALG.critical("Negative excess: no way to build a matrix")


def run_merge(config_filter, path_merged_file, path_purged_file, skip, t):
    args_merge = config_filter.compile_merge_command(
        path_merged_file, path_purged_file, skip, t
    )

    merge(args_merge)
