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

echo "=== Verifying OCI networking state ==="

COMPARTMENT_ID=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw compartment_id)
VCN_ID=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw vcn_id)
SUBNET_ID=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw public_subnet_id)
IGW_ID=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw internet_gateway_id)
RT_ID=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw public_route_table_id)
SL_ID=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw public_security_list_id)

echo "4. Checking VCN exists and is AVAILABLE..."
oci network vcn get --vcn-id "$VCN_ID" --profile "$PROFILE" \
  --query "data.{name:\"display-name\", cidr:\"cidr-blocks\", state:\"lifecycle-state\"}" \
  --output table

echo "5. Checking public subnet exists and is AVAILABLE..."
oci network subnet get --subnet-id "$SUBNET_ID" --profile "$PROFILE" \
  --query "data.{name:\"display-name\", cidr:\"cidr-block\", state:\"lifecycle-state\"}" \
  --output table

echo "6. Checking Internet Gateway is enabled..."
oci network internet-gateway get --ig-id "$IGW_ID" --profile "$PROFILE" \
  --query "data.{name:\"display-name\", enabled:\"is-enabled\", state:\"lifecycle-state\"}" \
  --output table

echo "7. Checking route table has default route to IGW..."
oci network route-table get --rt-id "$RT_ID" --profile "$PROFILE" \
  --query "data.\"route-rules\"" \
  --output table

echo "8. Checking security list ingress/egress rules..."
oci network security-list get --security-list-id "$SL_ID" --profile "$PROFILE" \
  --query "data.{ingress:\"ingress-security-rules\", egress:\"egress-security-rules\"}"

echo "=== Verifying OCI compute state ==="

INSTANCE_ID=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw instance_id)
EXPECTED_IP=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw instance_public_ip)
EXPECTED_SHAPE=$(cd "$(dirname "$0")/../infra/oci" && terraform output -raw instance_shape)

echo "9. Checking compute instance exists and is RUNNING..."
ACTUAL_STATE=$(oci compute instance get --instance-id "$INSTANCE_ID" --profile "$PROFILE" \
  --query "data.\"lifecycle-state\"" --raw-output)
if [ "$ACTUAL_STATE" != "RUNNING" ]; then
  echo "FAIL: instance state is $ACTUAL_STATE, expected RUNNING"
  exit 1
fi
oci compute instance get --instance-id "$INSTANCE_ID" --profile "$PROFILE" \
  --query "data.{name:\"display-name\", shape:shape, state:\"lifecycle-state\"}" \
  --output table
echo "PASS: instance is RUNNING"

echo "10. Checking instance shape matches Terraform output..."
ACTUAL_SHAPE=$(oci compute instance get --instance-id "$INSTANCE_ID" --profile "$PROFILE" \
  --query "data.shape" --raw-output)
if [ "$ACTUAL_SHAPE" != "$EXPECTED_SHAPE" ]; then
  echo "FAIL: shape mismatch — Terraform says $EXPECTED_SHAPE, actual is $ACTUAL_SHAPE"
  exit 1
fi
echo "PASS: shape matches Terraform output ($ACTUAL_SHAPE)"

echo "11. Checking public IP matches Terraform output..."
ACTUAL_IP=$(oci compute instance list-vnics --instance-id "$INSTANCE_ID" --profile "$PROFILE" \
  --query "data[0].\"public-ip\"" --raw-output)
if [ "$ACTUAL_IP" != "$EXPECTED_IP" ]; then
  echo "FAIL: public IP mismatch — Terraform says $EXPECTED_IP, actual is $ACTUAL_IP"
  exit 1
fi
echo "PASS: public IP matches Terraform output ($ACTUAL_IP)"

echo "=== Verification complete ==="
