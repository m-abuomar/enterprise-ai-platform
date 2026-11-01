#!/usr/bin/env bash
# scripts/vm-ip.sh
# Prints the public IP of a RUNNING instance, found by exact name.
# With no name, prints the Terraform-managed first VM's IP (the old default).
# Usage: scripts/vm-ip.sh [name]

set -uo pipefail
export SUPPRESS_LABEL_WARNING=True

NAME="${1:-}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tf() { (cd "$ROOT/infra/oci" && terraform output -raw "$1"); }

if [ -z "$NAME" ]; then
  tf instance_public_ip 2>/dev/null
  exit 0
fi

COMPARTMENT_ID="$(tf compartment_id)" || exit 1
COUNT="$(oci compute instance list --compartment-id "$COMPARTMENT_ID" \
  --display-name "$NAME" --lifecycle-state RUNNING \
  --query 'length(data)')" || exit 1
if [ "${COUNT:-0}" != "1" ]; then
  echo "Expected exactly one RUNNING instance named $NAME, found ${COUNT:-0}." >&2
  exit 1
fi
ID="$(oci compute instance list --compartment-id "$COMPARTMENT_ID" \
  --display-name "$NAME" --lifecycle-state RUNNING \
  --query 'data[0].id' --raw-output)" || exit 1
oci compute instance list-vnics --instance-id "$ID" \
  --query 'data[0]."public-ip"' --raw-output
