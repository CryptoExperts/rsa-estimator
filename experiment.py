from dataclasses import dataclass
from typing import Optional, tuple, list, Any
import pathlib

from bin_wrappers import polyselect, polyselect_ropt
from read_config import load_config_polyselect, load_config_polyselect_ropt

from Crypto.Util.number import getPrime



# An experiment calling successively the two binaries `polyselect` and `polyselect_ropt`, logging the two outputs
@dataclass
class Experiment:
    name: str
    suffix: str
    N: Optional[int]    # Let it blank if it is specified in the config



    def load_config_polyselect(self)-> tuple[Optional[int], int, int]:
        return load_config_polyselect(filename=f"{pathlib.Path(__file__).parent.resolve()}/configs/config_{self.name}.json")


    def load_config_polyselect_ropt(self)-> tuple[tuple[Optional[int], int, int], list[Any]]:
        return load_config_polyselect_ropt(filename=f"configs/config_{self.name}.json")
    


    def output_log_filename(self, kind: str) -> str:
        return f"{pathlib.Path(__file__).parent.resolve()}/data/experiment_{self.name}/{kind}_{self.name}_{self.suffix}.log"


    def run(self):
        N, degree, P, extra_args = self.load_config_polyselect()
        if N is None:
            assert self.N, "N is not specified in the config file, nor in the Experiment object"
            N = self.N
            
        logs_polyselect = polyselect(N, degree, P, extra_flags=extra_args)

        with open(self.output_log_filename("polyselect"), "w") as f:
            f.write(logs_polyselect)

        filename_input_ropt, extra_args = self.load_config_polyselect_ropt()
        if filename_input_ropt is None:
            filename_input_ropt =  self.output_log_filename("polyselect") #output of `polyselect`` is the input of `polyselect_ropt`

        logs_polyselect_ropt = polyselect_ropt(filename_input_ropt, extra_flags=extra_args)

        with open(self.output_log_filename("polyselect_ropt"), "w") as f:
            f.write(logs_polyselect_ropt)




def create_experiment_random_N(name: str, suffix: str, bitsize_N: int) -> Experiment:
    p = getPrime(bitsize // 2)
    q = getPrime(bitsize // 2)
    N = p * q
    return Experiment(name, suffix, )