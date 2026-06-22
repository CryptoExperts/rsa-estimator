import json
import logging
import sys

from sage.all import *

# This file load the entirety if the sage code and offers an API for the python project to call these functions. This is ran with sage so is not included in the module tree like the rest of the project.

sage_bridge_logger = logging.getLogger("rsa_estimator.sage_bridge")
path_sage_script = "./src/polynomial_generation/crt.sage"


load(path_sage_script)
sage_bridge_logger.info(f"Path of the sage script: {path_sage_script}")


def main():
    payload = json.loads(sys.argv[1])
    fn = payload["function"]
    args = payload["args"][0]
    if fn == "forge_polynomial":
        str(forge_polynomial(*args))
        # this doesn't return anything, just write the best polynomial in a file
    elif fn == "resultant_wrapper":
        result = linear_resultant_in_Z(*args)
        # print serialized result to stdout
        print(json.dumps({"resultant": int(result)}))
    else:
        raise ValueError(f"Unknown function: {fn}")


if __name__ == "__main__":
    main()
