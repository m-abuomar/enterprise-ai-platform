#!/usr/bin/env bash
# scripts/wait-for-a1-capacity.sh
# Retries a compute instance launch until OCI capacity frees up (or succeeds immediately
# for shapes with reliable capacity, like E2.1.Micro).
# Handles "Out of host capacity", rate limits (429), and network/connection
# timeouts as retryable. Any other error stops the script for manual review.
# Ctrl+C to stop at any time.

set -uo pipefail

# ---- Fixed config (same for either shape) ----
COMPARTMENT_ID="ocid1.compartment.oc1..aaaaaaaaey7kby5xx77m5jlsirtfyrk4uwbk44mux4h5mbt4ucoobkrxk2oa"
AVAILABILITY_DOMAIN="puET:AP-SYDNEY-1-AD-1"
SUBNET_ID="ocid1.subnet.oc1.ap-sydney-1.aaaaaaaapvsjvncfjbtdvtrjqem6kjqk3uvlyod2suhdydecbxg55ew6r6la"
SSH_KEY_PATH="$HOME/.ssh/oci_capstone_compute.pub"

# ---- Shape config: DISABLED — VM.Standard.E2.1.Micro (x86, fixed shape, reliable capacity) ----
# SHAPE="VM.Standard.E2.1.Micro"
# IMAGE_ID="ocid1.image.oc1.ap-sydney-1.REPLACE_WITH_E2_MICRO_UBUNTU_IMAGE_OCID"
# DISPLAY_NAME="capstone-compute-01-e2micro"
# SHAPE_CONFIG_ARGS=()   # E2.1.Micro is a fixed shape — no --shape-config needed

# ---- Shape config: ACTIVE — VM.Standard.A1.Flex (Ampere ARM, flexible shape, capacity-constrained) ----
# To switch back to A1, comment out the ACTIVE block above and uncomment this block instead.
SHAPE="VM.Standard.A1.Flex"
IMAGE_ID="ocid1.image.oc1.ap-sydney-1.aaaaaaaabtl4ncr2wrha5krfzl3etb66rpegvolpjgudr7nzvkkojpx33spa"
DISPLAY_NAME="capstone-compute-a1"
OCPUS="${OCPUS:-2}"
MEMORY_GB="${MEMORY_GB:-12}"
SHAPE_CONFIG_ARGS=(--shape-config "{\"ocpus\": ${OCPUS}, \"memoryInGBs\": ${MEMORY_GB}}")

# ---- Retry tuning ----
CAPACITY_RETRY_INTERVAL_SECONDS=60
RATE_LIMIT_RETRY_INTERVAL_SECONDS=120
NETWORK_RETRY_INTERVAL_SECONDS=30
MAX_CONSECUTIVE_UNKNOWN_ERRORS=3

attempt=1
unknown_error_streak=0

while true; do
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] Attempt #${attempt}: launching instance (shape: ${SHAPE})..."

  output=$(oci compute instance launch \
    --compartment-id "$COMPARTMENT_ID" \
    --availability-domain "$AVAILABILITY_DOMAIN" \
    --shape "$SHAPE" \
    "${SHAPE_CONFIG_ARGS[@]}" \
    --image-id "$IMAGE_ID" \
    --subnet-id "$SUBNET_ID" \
    --assign-public-ip true \
    --display-name "$DISPLAY_NAME" \
    --metadata "{\"ssh_authorized_keys\": \"$(cat "$SSH_KEY_PATH")\"}" \
    --wait-for-state RUNNING 2>&1)

  if echo "$output" | grep -q '"lifecycle-state": "RUNNING"'; then
    echo "SUCCESS — instance is RUNNING."
    echo "$output"
    break
  fi


  if echo "$output" | grep -q '"code": "InternalError"' && echo "$output" | grep -qi "Out of host capacity"; then
    echo "  -> Out of capacity. Retrying in ${CAPACITY_RETRY_INTERVAL_SECONDS}s..."
    unknown_error_streak=0
    attempt=$((attempt + 1))
    sleep "$CAPACITY_RETRY_INTERVAL_SECONDS"
    continue
  fi

  if echo "$output" | grep -q '"code": "TooManyRequests"'; then
    echo "  -> Rate limited. Backing off for ${RATE_LIMIT_RETRY_INTERVAL_SECONDS}s..."
    unknown_error_streak=0
    attempt=$((attempt + 1))
    sleep "$RATE_LIMIT_RETRY_INTERVAL_SECONDS"
    continue
  fi

  if echo "$output" | grep -qi "RequestException" || echo "$output" | grep -qi "connection.*timed out" || echo "$output" | grep -qi "connection.*refused"; then
    echo "  -> Network/connection error. Retrying in ${NETWORK_RETRY_INTERVAL_SECONDS}s..."
    unknown_error_streak=0
    attempt=$((attempt + 1))
    sleep "$NETWORK_RETRY_INTERVAL_SECONDS"
    continue
  fi

  unknown_error_streak=$((unknown_error_streak + 1))
  echo "Unrecognized error (streak: ${unknown_error_streak}/${MAX_CONSECUTIVE_UNKNOWN_ERRORS}):"
  echo "$output"

  if [ "$unknown_error_streak" -ge "$MAX_CONSECUTIVE_UNKNOWN_ERRORS" ]; then
    echo "Too many unrecognized errors in a row — stopping for manual review."
    exit 1
  fi

  attempt=$((attempt + 1))
  sleep "$NETWORK_RETRY_INTERVAL_SECONDS"
done
