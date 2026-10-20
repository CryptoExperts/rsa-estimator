import os
import sys
from time import sleep

import requests

if __name__ == "__main__":
    num_digits = sys.argv[1]
    machine = sys.argv[2]
    if machine not in ["grdix", "grvingt"]:
        raise ValueError("run should be 'grdix' or 'grvingt'")

    run = sys.argv[3]
    if run not in ["pipeline", "las"]:
        raise ValueError("run should be 'pipeline' or 'las'")

    # When querying the API from the frontends, users are already identified.
    # However, if using this script from outside of Grid'5000, g5k_auth
    # must be a tuple of strings: (username, password)
    password = input("Enter Grid5k password:")
    g5k_auth = ("nbon", password)

    site_id = "nancy"

    api_job_url = f"https://api.grid5000.fr/stable/sites/{site_id}/jobs"

    payload = {
        "resources": "nodes=1,walltime=12:00",
        "directory": "~/rsa_estimator",
        "command": f"./run_grid5k.sh {num_digits}"
        if run == "pipeline"
        else f"./run_grid5k_las_only.sh {num_digits}",
        "stderr": f"OAR_logs/OAR.%jobid%_{num_digits}.stderr",
        "stdout": f"OAR_logs/OAR.%jobid%_{num_digits}.stdout",
        "properties": f"(cluster='{machine}')",
        "project": "cryptanalyse",
        "name": f"est_{num_digits}_{run}",
        "queue": "abaca",
        "notify": "mail:nicolas.bon@cryptoexperts.com",
    }

    job = requests.post(api_job_url, data=payload, auth=g5k_auth).json()
    job_id = job["uid"]

    print(f"Job submitted ({job_id})")
