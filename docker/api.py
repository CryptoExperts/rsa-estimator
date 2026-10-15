import os
import sys
from time import sleep

import requests

if __name__ == "__main__":
    num_digits = sys.argv[1]

    # When querying the API from the frontends, users are already identified.
    # However, if using this script from outside of Grid'5000, g5k_auth
    # must be a tuple of strings: (username, password)
    password = input("Enter Grid5k password:")
    g5k_auth = ("nbon", password)

    site_id = "nancy"
    cluster = "grvingt"

    api_job_url = f"https://api.grid5000.fr/stable/sites/{site_id}/jobs"

    payload = {
        "resources": "nodes=1,walltime=12:00",
        "directory": "~/rsa_estimator",
        "command": f"./run_grid5k.sh {num_digits}",
        "stderr": f"OAR_logs/OAR.%jobid%_{num_digits}.stderr",
        "stdout": f"OAR_logs/OAR.%jobid%_{num_digits}.stdout",
        "properties": f"(cluster='{cluster}')",
        "project": "cryptanalyse",
        "name": f"estimator_{num_digits}",
        "queue": "abaca",
        "notify": "mail:nicolas.bon@cryptoexperts.com",
    }

    job = requests.post(api_job_url, data=payload, auth=g5k_auth).json()
    job_id = job["uid"]

    print(f"Job submitted ({job_id})")
