import pathlib
from math import log2

from experiment import create_experiment_random_N


def experiment_with_parameters_cado_NFS():
    prefix_path = pathlib.Path(
        f"{pathlib.Path(__file__).parent.resolve()}/configs/config_with_parameters_cado_NFS/"
    )

    for degree in [4, 5, 6]:
        for num_digits in range(30, 321):
            if (prefix_path / f"degree_{degree}/{num_digits}_digits").exists():
                try:  # the search randomly crashes so I protect it like I can
                    print(f"d={degree}; num_digits={num_digits}")
                    experiment = create_experiment_random_N(
                        "with_parameters_cado_NFS",
                        [f"degree_{degree}", f"{num_digits}_digits"],
                        round(num_digits * log2(10)),
                    )
                    experiment.run_reduced_version(50)
                except:
                    print("ouille")
                    continue


def experiment_different_sizes_for_N_several_degrees():
    for d in [4, 5, 6]:
        for bitsize in range(200, 1000, 20):
            experiment = create_experiment_random_N(
                "different_size_for_N", [f"degree_{d}", f"{bitsize}_bits"], bitsize
            )
            experiment.run_all()


# def experiment_remove_filter():
#     """
#     CAUTION: This requires to recompile Cado-NFS with the filters removed
#     """
#     Experiment("remove_filter", "full", None).run()


# def experiment_remove_first_filter():
#     """
#     CAUTION: This requires to recompile Cado-NFS with only the first filter removed
#     """
#     Experiment("remove_first_filter", "full", None).run()


# def experiment_remove_second_filter():
#     """
#     CAUTION: This requires to recompile Cado-NFS with only the second filter removed
#     """
#     Experiment("remove_second_filter", "full", None).run()


def quick_test_parameters_cado(degree, num_digits):
    experiment = create_experiment_random_N(
        "with_parameters_cado_NFS",
        [f"degree_{degree}", f"{num_digits}_digits"],
        round(num_digits * log2(10)),
    )
    experiment.run_all()


if __name__ == "__main__":
    experiment_with_parameters_cado_NFS()

    # print("enter_degree then num_digits:")
    # degree, num_digits = map(int, input().split())
    # quick_test_parameters_cado(degree, num_digits)
