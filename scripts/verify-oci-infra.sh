#!/bin/bash
set -e

PROFILE="capstone"
TENANCY_OCID="ocid1.tenancy.oc1..aaaaaaaaqwbxrpzsb6ihzhgsqfq6lmiq7ip7cq23zf22rukk5qjrwnpg5ysa"
COMPARTMENT_NAME="capstone-ai-platform"
GROUP_NAME="capstone-admins"
POLICY_NAME="capstone-admins-policy"

echo "=== Verifying OCI infrastructure state ==="

echo "1. Checking compartment exists and is ACTIVE..."
oci iam compartment list --compartment-id "$TENANCY_OCID" --profile "$PROFILE" \
  --query "data[?name=='$COMPARTMENT_NAME'] | [0].{name:name, state:\"lifecycle-state\"}" \
  --output table

echo "2. Checking group exists..."
oci iam group list --compartment-id "$TENANCY_OCID" --profile "$PROFILE" \
  --query "data[?name=='$GROUP_NAME'] | [0].{name:name, state:\"lifecycle-state\"}" \
  --output table

echo "3. Checking policy statements..."
oci iam policy list --compartment-id "$TENANCY_OCID" --profile "$PROFILE" \
  --query "data[?name=='$POLICY_NAME'] | [0].statements" \
  --output table

echo "=== Verification complete ==="