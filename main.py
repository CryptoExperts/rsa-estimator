import pathlib
from math import log2

from experiment import Experiment, create_experiment_random_N


def quick_experiment_100_digits():
    experiment = Experiment("quick_experiment_100_digits", [])
    experiment.run_polyselect()


def experiment_many_measurements_for_same_N():
    for num_digits in [165, 185, 210]:
        for i in range(0, 1):
            experiment = create_experiment_random_N(
                "many_measurements_for_same_N",
                [f"{num_digits}_digits", f"{i}-th_try"],
                round(num_digits * log2(10)),
            )
            experiment.run_polyselect()


def experiment_with_parameters_cado_NFS():
    prefix_path = pathlib.Path(
        f"{pathlib.Path(__file__).parent.resolve()}/configs/config_with_parameters_cado_NFS/"
    )

    for degree in [5, 4, 6]:
        for num_digits in range(30, 321):
            if (prefix_path / f"degree_{degree}/{num_digits}_digits").exists():
                print(f"d={degree}; num_digits={num_digits}")
                experiment = create_experiment_random_N(
                    "with_parameters_cado_NFS",
                    [f"degree_{degree}", f"{num_digits}_digits"],
                    round(num_digits * log2(10)),
                )
                experiment.run_reduced_version(50)


def experiment_different_sizes_for_N_several_degrees():
    for d in [4, 5, 6]:
        for bitsize in range(200, 1000, 20):
            experiment = create_experiment_random_N(
                "different_size_for_N", [f"degree_{d}", f"{bitsize}_bits"], bitsize
            )
            experiment.run_all()


if __name__ == "__main__":
    from config import load_config_from_cado_parameter_file
    from bin_wrappers import polyselect
    num_digits = 60
    configs_holder = load_config_from_cado_parameter_file(f"/home/nicolas/research/inria_kleptomaniac/inria_kleptomaniak_cado_nfs/parameters/factor/params.c{num_digits}")
    configs_holder.config_polyselect.__setattr__("incr", 2500)
    output_polyselect = polyselect(configs_holder.config_polyselect.compile_cmd())
    with open("/tmp/truc.polys") as f:
        f.write(output_polyselect)
