#!/usr/bin/env bash
set -e

# create venv if it does not exist
if [ ! -d ".venv_rsa" ]; then
  python3 -m venv .venv_rsa
fi

# activate venv
source .venv_rsa/bin/activate

# upgrade pip
pip install --upgrade pip
pip install -r requirements.txt

# install git hooks
pre-commit install
nbstripout --install

echo "✅ venv ready, pre-commit and nbstripout installed"
