#!/usr/bin/env bash
# scripts/launch-oci-instance.sh
# Launches one more compute instance next to the existing capstone VM.
# Usage: scripts/launch-oci-instance.sh <name> [shape]
# Reads compartment, subnet, availability domain and image from the
# existing setup (terraform output + the first VM). Never touches Terraform state.
# If the name is taken, prints the next free name and exits; it never renames for you.
# Env overrides: IMAGE_ID (required if the shape differs from the first VM),
# OCPUS / MEMORY_GB (flexible shapes only).
# MAX_ATTEMPTS (default 0 = retry until you press Ctrl+C; otherwise stop with exit code 3
# after that many failed attempts) and the retry intervals in seconds:
# CAPACITY_RETRY_INTERVAL_SECONDS (60), RATE_LIMIT_RETRY_INTERVAL_SECONDS (120),
# NETWORK_RETRY_INTERVAL_SECONDS (30).

set -uo pipefail
export SUPPRESS_LABEL_WARNING=True

NAME="${1:-}"
SHAPE="${2:-VM.Standard.E2.1.Micro}"
if [ -z "$NAME" ]; then
  echo "Usage: $0 <name> [shape]" >&2
  exit 2
fi

MAX_ATTEMPTS="${MAX_ATTEMPTS:-0}"
if ! [[ "$MAX_ATTEMPTS" =~ ^[0-9]+$ ]]; then
  echo "MAX_ATTEMPTS must be a whole number (0 = no limit), got: $MAX_ATTEMPTS" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SSH_KEY_PATH="${SSH_KEY_PATH:-$HOME/.ssh/oci_capstone_compute.pub}"
tf() { (cd "$ROOT/infra/oci" && terraform output -raw "$1"); }

COMPARTMENT_ID="$(tf compartment_id)" || exit 1
SUBNET_ID="$(tf public_subnet_id)" || exit 1
FIRST_ID="$(tf instance_id)" || exit 1
FIRST_SHAPE="$(tf instance_shape)" || exit 1

AVAILABILITY_DOMAIN="$(oci compute instance get --instance-id "$FIRST_ID" \
  --query 'data."availability-domain"' --raw-output)" || exit 1
if [ -z "${IMAGE_ID:-}" ]; then
  if [ "$SHAPE" != "$FIRST_SHAPE" ]; then
    echo "Shape differs from the first VM ($FIRST_SHAPE): set IMAGE_ID to a matching image." >&2
    exit 2
  fi
  IMAGE_ID="$(oci compute instance get --instance-id "$FIRST_ID" \
    --query 'data."source-details"."image-id"' --raw-output)" || exit 1
fi

name_taken() {
  local n
  n="$(oci compute instance list --compartment-id "$COMPARTMENT_ID" \
    --display-name "$1" \
    --query 'length(data[?"lifecycle-state"!=`"TERMINATED"`])')" \
    || { echo "Could not list instances." >&2; exit 1; }
  [ "${n:-0}" != "0" ]
}

suggest_name() {
  local base num width n cand
  if [[ "$1" =~ ^(.*[^0-9])([0-9]+)$ ]]; then
    base="${BASH_REMATCH[1]}"; num="${BASH_REMATCH[2]}"; width=${#num}
  else
    base="$1-"; num=1; width=2
  fi
  n=$((10#$num))
  for _ in 1 2 3 4 5; do
    n=$((n + 1))
    cand="$(printf '%s%0*d' "$base" "$width" "$n")"
    if ! name_taken "$cand"; then echo "$cand"; return 0; fi
  done
  return 1
}

if name_taken "$NAME"; then
  echo "An instance named $NAME already exists (not terminated)." >&2
  NEXT="$(suggest_name "$NAME")" && echo "Try: $0 $NEXT" >&2
  exit 1
fi

echo "Resolved config for '$NAME': shape=$SHAPE, availability domain=$AVAILABILITY_DOMAIN"

SHAPE_CONFIG_ARGS=()
if [[ "$SHAPE" == *.Flex ]]; then
  OCPUS="${OCPUS:-2}"
  MEMORY_GB="${MEMORY_GB:-12}"
  SHAPE_CONFIG_ARGS=(--shape-config "{\"ocpus\": ${OCPUS}, \"memoryInGBs\": ${MEMORY_GB}}")
fi

CAPACITY_RETRY_INTERVAL_SECONDS="${CAPACITY_RETRY_INTERVAL_SECONDS:-60}"
RATE_LIMIT_RETRY_INTERVAL_SECONDS="${RATE_LIMIT_RETRY_INTERVAL_SECONDS:-120}"
NETWORK_RETRY_INTERVAL_SECONDS="${NETWORK_RETRY_INTERVAL_SECONDS:-30}"
MAX_CONSECUTIVE_UNKNOWN_ERRORS=3

print_vm_ip() {
  local id ip
  id="$(oci compute instance list --compartment-id "$COMPARTMENT_ID" \
    --display-name "$NAME" --lifecycle-state RUNNING \
    --query 'data[0].id' --raw-output)" || return 1
  ip="$(oci compute instance list-vnics --instance-id "$id" \
    --query 'data[0]."public-ip"' --raw-output)" || return 1
  echo "VM_IP=${ip}"
}

# Called after attempt has been incremented: stop instead of waiting once the limit is used up.
pause() {
  if [ "$MAX_ATTEMPTS" -gt 0 ] && [ "$attempt" -gt "$MAX_ATTEMPTS" ]; then
    echo "Stopped after ${MAX_ATTEMPTS} attempt(s) without a launch." >&2
    exit 3
  fi
  sleep "$1"
}

attempt=1
unknown_error_streak=0

while true; do
  if [ "$attempt" -gt 1 ] && name_taken "$NAME"; then
    echo "An instance named $NAME now exists, so an earlier attempt may have created it. Check the Console before retrying." >&2
    exit 1
  fi
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] Attempt #${attempt}: launching $NAME (shape: ${SHAPE})..."

  output=$(oci compute instance launch \
    --compartment-id "$COMPARTMENT_ID" \
    --availability-domain "$AVAILABILITY_DOMAIN" \
    --shape "$SHAPE" \
    "${SHAPE_CONFIG_ARGS[@]}" \
    --image-id "$IMAGE_ID" \
    --subnet-id "$SUBNET_ID" \
    --assign-public-ip true \
    --display-name "$NAME" \
    --metadata "{\"ssh_authorized_keys\": \"$(cat "$SSH_KEY_PATH")\"}" \
    --wait-for-state RUNNING 2>&1)

  if echo "$output" | grep -q '"lifecycle-state": "RUNNING"'; then
    echo "SUCCESS - $NAME is RUNNING."
    print_vm_ip
    break
  fi

  if echo "$output" | grep -q '"code": "InternalError"' && echo "$output" | grep -qi "Out of host capacity"; then
    echo "  -> Out of capacity. Retrying in ${CAPACITY_RETRY_INTERVAL_SECONDS}s..."
    unknown_error_streak=0
    attempt=$((attempt + 1))
    pause "$CAPACITY_RETRY_INTERVAL_SECONDS"
    continue
  fi

  if echo "$output" | grep -q '"code": "TooManyRequests"'; then
    echo "  -> Rate limited. Backing off for ${RATE_LIMIT_RETRY_INTERVAL_SECONDS}s..."
    unknown_error_streak=0
    attempt=$((attempt + 1))
    pause "$RATE_LIMIT_RETRY_INTERVAL_SECONDS"
    continue
  fi

  if echo "$output" | grep -qi "RequestException" || echo "$output" | grep -qi "connection.*timed out" || echo "$output" | grep -qi "connection.*refused"; then
    echo "  -> Network/connection error. Retrying in ${NETWORK_RETRY_INTERVAL_SECONDS}s..."
    unknown_error_streak=0
    attempt=$((attempt + 1))
    pause "$NETWORK_RETRY_INTERVAL_SECONDS"
    continue
  fi

  unknown_error_streak=$((unknown_error_streak + 1))
  echo "Unrecognized error (streak: ${unknown_error_streak}/${MAX_CONSECUTIVE_UNKNOWN_ERRORS}):"
  echo "$output"

  if [ "$unknown_error_streak" -ge "$MAX_CONSECUTIVE_UNKNOWN_ERRORS" ]; then
    echo "Too many unrecognized errors in a row - stopping for manual review."
    exit 1
  fi

  attempt=$((attempt + 1))
  pause "$NETWORK_RETRY_INTERVAL_SECONDS"
done
