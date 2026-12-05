#!/usr/bin/env bash
# One-time preparation of an Ubuntu server for the Spark testbed.
# Installs Docker and python3-venv with apt (asks for the sudo password), lets the
# current user run Docker, creates a Python virtual environment in the repository
# and downloads the Spark image. Nothing else on the machine is changed.
set -euo pipefail
cd "$(dirname "$0")/.."

sudo apt-get update
sudo apt-get install -y docker.io python3-venv
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet numpy pandas matplotlib

sudo docker pull apache/spark:3.5.3-python3

echo
echo "Done. Log out and log in again (or run: newgrp docker) so that Docker works without sudo,"
echo "then check with:  docker ps"
