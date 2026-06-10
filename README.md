
# Installation

Run the script in rsa_estimator

```
cd rsa_estimator
chmod +x setup_venv.sh
./setup_venv.sh
```

This will create the virtual environment, as well as installing git hooks.

- Create a symlink to the build folder for your machine of Cado-NFS

```
ln $PATH_BULD_CADO_NFS$ build/
```

# SSH tunnels
There are two tunnels:
- the one that allows to remotely connect to Jupyter notebooks
- the one that allows to tunnel the logs of RSa Estimator to the GUI that runs on my client machine.
Running the script `./run_notebook_client.sh` on the client and `./run_notebook_server.sh` on the server setup both.


# Pad Inria
https://notes.inria.fr/OKF7IKcPQmaZKk07lgvcTA?view
