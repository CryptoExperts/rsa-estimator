from bin_wrappers import las


def run_las(
    configs_holder, path_polynomial, path_factor_base, path_output_las, t, n_samples
):

    las(
        configs_holder.config_las.compile_command_makefb(
            path_polynomial, path_factor_base
        ),
        configs_holder.config_las.compile_command_las(
            path_polynomial,
            path_factor_base,
            path_output_las,
            t=t,
            n_sample=n_samples,
        ),
    )

    # compute
