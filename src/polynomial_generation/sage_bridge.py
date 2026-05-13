import json
import os
import pathlib
import sys

from sage.all import *

load("./src/polynomial_generation/crt.sage")


def main():
    payload = json.loads(sys.argv[1])
    fn = payload["function"]
    args = payload["args"][0]
    if fn == "forge_polynomial":
        str(forge_polynomial(*args))
        # this doesn't return anything, just write the best polynomial in a file
    elif fn == "resultant_wrapper":
        result = compute_resultant(*args)
        # print serialized result to stdout
        print(json.dumps({"resultant": int(result)}))
    else:
        raise ValueError(f"Unknown function: {fn}")


if __name__ == "__main__":
    main()
