#!/usr/bin/env bash
# scripts/vm-bootstrap.sh
# Prepares a fresh Ubuntu VM for the production stack (Story 1.8.3): Docker Engine and the
# Compose plugin, the docker group, a permanent swapfile and the deploy directory.
# Safe to run more than once. Run on the VM as the normal login user, not root:
#   ssh -i ~/.ssh/oci_capstone_compute ubuntu@<ip> 'bash -s' < scripts/vm-bootstrap.sh
# It does not reboot, does not run apt upgrade and does not open any ports.
set -euo pipefail

SWAP_GB="${SWAP_GB:-2}"
DEPLOY_DIR="${DEPLOY_DIR:-$HOME/eai}"
ME="$(id -un)"

if [ "$(id -u)" -eq 0 ]; then
  echo "Run as the normal login user, not root." >&2
  exit 1
fi
. /etc/os-release
if [ "${ID:-}" != "ubuntu" ]; then
  echo "Expected Ubuntu, found ${ID:-unknown}." >&2
  exit 1
fi

echo "== 1/4 Docker =="
if sudo docker info >/dev/null 2>&1 && sudo docker compose version >/dev/null 2>&1; then
  echo "Docker and the Compose plugin are already installed: $(sudo docker --version)"
else
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<DOCKERSRC
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${UBUNTU_CODENAME:-$VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
DOCKERSRC
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker

echo "== 2/4 docker group =="
if id -nG "$ME" | tr ' ' '\n' | grep -qx docker; then
  echo "$ME is already in the docker group"
else
  sudo usermod -aG docker "$ME"
  echo "Added $ME to the docker group (takes effect at the next login)"
fi

echo "== 3/4 Swap (${SWAP_GB} GB) =="
if [ "$SWAP_GB" -gt 0 ]; then
  if swapon --show=NAME --noheadings | grep -qx /swapfile; then
    echo "Swapfile already active"
  else
    if [ ! -f /swapfile ]; then
      sudo fallocate -l "${SWAP_GB}G" /swapfile
      sudo chmod 600 /swapfile
      sudo mkswap /swapfile
    fi
    sudo swapon /swapfile
  fi
  if ! grep -qE '^/swapfile[[:space:]]' /etc/fstab; then
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
  fi
else
  echo "SWAP_GB=0, skipping swap"
fi

echo "== 4/4 Deploy directory =="
mkdir -p "$DEPLOY_DIR"
echo "$DEPLOY_DIR"

echo "== Summary =="
sudo docker --version
sudo docker compose version
swapon --show
free -m
df -h /
if [ -f /var/run/reboot-required ]; then
  echo "NOTE: a reboot is pending. Reboot when convenient: sudo reboot"
fi
