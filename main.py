def experiment_many_N():
    for bitsize in range(100, 600, 20):
        
        run_experiment("different_size_for_N", f"{bitsize}bits", override_N=N)



# def run_experiment(experiment_name, suffix, override_N=None):
#     N, degree, P, extra_args = load_config_polyselect(filename=f"{pathlib.Path(__file__).parent.resolve()}/configs/config_{experiment_name}.json")
#     if N is None:
#         N = override_N
        
#     logs_polyselect = polyselect(N, degree, P, extra_flags=extra_args)

#     with open(f"{pathlib.Path(__file__).parent.resolve()}/data/experiment_{experiment_name}/polyselect_{experiment_name}_{suffix}.log", "w") as f:
#         f.write(logs_polyselect)

#     filename_input_ropt, extra_args = load_config_polyselect_ropt(filename=f"{pathlib.Path(__file__).parent.resolve()}/configs/config_{experiment_name}.json")   
#     if filename_input_ropt is None:
#         filename_input_ropt =  f"{pathlib.Path(__file__).parent.resolve()}/data/experiment_{experiment_name}/polyselect_{experiment_name}_{suffix}.log"

#     logs_polyselect_ropt = polyselect_ropt(filename_input_ropt, extra_flags=extra_args)

#     with open(f"data/experiment_{experiment_name}/polyselect_ropt_{experiment_name}_{suffix}.log", "w") as f:
#         f.write(logs_polyselect_ropt)


if __name__ == '__main__':    
    experiment_many_N()


    
