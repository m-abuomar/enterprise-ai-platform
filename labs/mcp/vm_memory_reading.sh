#!/usr/bin/env bash
# Lab script for Story 2.6.2 item 5: one memory reading on the OCI VM, taken over SSH.
# Run it from the repo root on the laptop. It only reads: nothing is started, stopped or
# changed on the VM.
# Usage: bash labs/mcp/vm_memory_reading.sh <label>    (one word, no spaces)
# VM_IP and VM_KEY can be set in the environment; otherwise `make vm-ip` and the usual key.
# The cgroup lines appear only while a container named eai-mcp-lab exists on the VM.

set -uo pipefail

LABEL="${1:?usage: bash labs/mcp/vm_memory_reading.sh <label>}"
VM_KEY="${VM_KEY:-$HOME/.ssh/oci_capstone_compute}"
VM_IP="${VM_IP:-$(make -s vm-ip)}"

ssh -i "$VM_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=10 \
  "ubuntu@$VM_IP" 'bash -s' "$LABEL" <<'REMOTE'
echo "== reading: $1 =="
date -u +%FT%T.%3NZ
echo "-- free -m"
free -m
echo "-- swapon"
swapon --show
echo "-- docker stats"
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}"
if docker inspect eai-mcp-lab >/dev/null 2>&1; then
  echo "-- eai-mcp-lab cgroup (bytes)"
  docker exec eai-mcp-lab sh -c 'for f in memory.current memory.peak memory.swap.current; do printf "%s " "$f"; cat /sys/fs/cgroup/$f 2>&1; done; echo "memory.events:"; cat /sys/fs/cgroup/memory.events 2>&1'
  echo "-- eai-mcp-lab state"
  docker inspect -f "status={{.State.Status}} oomkilled={{.State.OOMKilled}} exit={{.State.ExitCode}}" eai-mcp-lab
fi
REMOTE
