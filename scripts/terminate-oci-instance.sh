#!/usr/bin/env bash
# scripts/terminate-oci-instance.sh
# Terminates ONE instance by exact name and deletes its boot volume.
# Usage: scripts/terminate-oci-instance.sh <name>
# Refuses the Terraform-managed first VM. You must type the name to confirm.

set -uo pipefail
export SUPPRESS_LABEL_WARNING=True

NAME="${1:-}"
[ -n "$NAME" ] || { echo "Usage: $0 <name>" >&2; exit 2; }

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
tf() { (cd "$ROOT/infra/oci" && terraform output -raw "$1"); }
COMPARTMENT_ID="$(tf compartment_id)" || exit 1
FIRST_ID="$(tf instance_id)" || exit 1
LIVE='data[?"lifecycle-state"!=`"TERMINATED"`]'

COUNT="$(oci compute instance list --compartment-id "$COMPARTMENT_ID" \
  --display-name "$NAME" --query "length($LIVE)")" || exit 1
if [ "${COUNT:-0}" != "1" ]; then
  echo "Expected exactly one live instance named $NAME, found ${COUNT:-0}. Nothing done." >&2
  exit 1
fi
ID="$(oci compute instance list --compartment-id "$COMPARTMENT_ID" \
  --display-name "$NAME" --query "$LIVE | [0].id" --raw-output)" || exit 1
if [ "$ID" = "$FIRST_ID" ]; then
  echo "$NAME is the Terraform-managed first VM. Refusing." >&2
  exit 1
fi

read -r -p "Type the name to confirm terminating it and deleting its boot volume: " ANSWER
[ "$ANSWER" = "$NAME" ] || { echo "Name did not match. Nothing done." >&2; exit 1; }

oci compute instance terminate --instance-id "$ID" \
  --preserve-boot-volume false --force --wait-for-state SUCCEEDED \
  && echo "Terminated $NAME."
