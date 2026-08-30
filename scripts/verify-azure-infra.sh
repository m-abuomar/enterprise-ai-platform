#!/usr/bin/env bash
set -euo pipefail

echo "=== Azure Infra Verification ==="

RG_NAME="capstone-ai-platform-rg"
EXPECTED_LOCATION="australiasoutheast"

echo -n "Checking Azure CLI auth... "
if az account show > /dev/null 2>&1; then
  echo "PASS"
else
  echo "FAIL — not logged in. Run 'az login' first."
  exit 1
fi

echo -n "Checking resource group exists and is provisioned... "
STATE=$(az group show --name "$RG_NAME" --query "properties.provisioningState" -o tsv 2>/dev/null || echo "NOTFOUND")
if [ "$STATE" == "Succeeded" ]; then
  echo "PASS"
else
  echo "FAIL (state: $STATE)"
  exit 1
fi

echo -n "Checking resource group location... "
LOCATION=$(az group show --name "$RG_NAME" --query "location" -o tsv)
if [ "$LOCATION" == "$EXPECTED_LOCATION" ]; then
  echo "PASS ($LOCATION)"
else
  echo "FAIL (got $LOCATION, expected $EXPECTED_LOCATION)"
  exit 1
fi

echo -n "Checking resource group tags... "
PROJECT_TAG=$(az group show --name "$RG_NAME" --query "tags.project" -o tsv)
STORY_TAG=$(az group show --name "$RG_NAME" --query "tags.story" -o tsv)
if [ "$PROJECT_TAG" == "capstone-ai-platform" ] && [ "$STORY_TAG" == "0.8" ]; then
  echo "PASS"
else
  echo "FAIL (project=$PROJECT_TAG, story=$STORY_TAG)"
  exit 1
fi

echo "=== All checks passed ==="