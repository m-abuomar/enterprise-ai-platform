## Lab Runbook (0.6.2)

Manual CLI walkthrough to validate resource relationships before writing
Terraform. All resources created as throwaways and torn down after.

### Setup

```bash
oci iam compartment list --profile capstone
cd infra/oci && terraform output compartment_id
export COMPARTMENT_ID=<compartment ocid>
```

### 1. Create VCN

```bash
oci network vcn create \
  --compartment-id $COMPARTMENT_ID \
  --cidr-blocks '["10.0.0.0/16"]' \
  --display-name "lab-test-vcn" \
  --dns-label "labtestvcn" \
  --profile capstone
export VCN_ID=<vcn ocid>
```

### 2. Create public subnet

```bash
oci network subnet create \
  --compartment-id $COMPARTMENT_ID \
  --vcn-id $VCN_ID \
  --cidr-block "10.0.1.0/24" \
  --display-name "lab-public-subnet" \
  --dns-label "labpublic" \
  --profile capstone
export SUBNET_ID=<subnet ocid>
```

### 3. Create Internet Gateway

```bash
oci network internet-gateway create \
  --compartment-id $COMPARTMENT_ID \
  --vcn-id $VCN_ID \
  --display-name "lab-igw" \
  --is-enabled true \
  --profile capstone
export IGW_ID=<igw ocid>
```

### 4. Wire route table to IGW

```bash
oci network route-table list \
  --compartment-id $COMPARTMENT_ID --vcn-id $VCN_ID --profile capstone
export RT_ID=<default route table ocid>

oci network route-table update \
  --rt-id $RT_ID \
  --route-rules '[{"destination":"0.0.0.0/0","destinationType":"CIDR_BLOCK","networkEntityId":"'$IGW_ID'"}]' \
  --profile capstone --force
```

### 5. Inspect default security list

```bash
oci network security-list list \
  --compartment-id $COMPARTMENT_ID --vcn-id $VCN_ID --profile capstone
export SL_ID=<default security list ocid>

oci network security-list get \
  --security-list-id $SL_ID --profile capstone
```

Confirmed: default egress = all-protocol/0.0.0.0/0; default ingress = SSH
(port 22) only from 0.0.0.0/0.

### 6. Verify

```bash
oci network vcn list --compartment-id $COMPARTMENT_ID --profile capstone
oci network subnet list --compartment-id $COMPARTMENT_ID --vcn-id $VCN_ID --profile capstone
```

### 7. Teardown (reverse dependency order)

```bash
# Delete subnet first
oci network subnet delete --subnet-id $SUBNET_ID --profile capstone --force

# Clear route table rules BEFORE deleting the IGW — OCI blocks IGW deletion
# while a route rule still references it (Conflict/409 error otherwise)
oci network route-table update \
  --rt-id $RT_ID \
  --route-rules '[]' \
  --profile capstone --force

# Now safe to delete the IGW
oci network internet-gateway delete --ig-id $IGW_ID --profile capstone --force

# Finally the VCN
oci network vcn delete --vcn-id $VCN_ID --profile capstone --force
```

Route table and security list are auto-managed defaults — deleted
automatically with the VCN, no separate delete needed. The security list
itself needed no cleanup step (untouched from its default state in this
lab), but its OCID was captured in step 5 for reference.

### Key takeaways for Terraform (0.6.3/0.6.4)

- Dependency chain: VCN → subnet + IGW (parallel) → route table rule
  (depends on IGW existing) → security list rules
- **Gotcha confirmed hands-on:** the IGW can't be deleted while the route
  table still has a rule referencing it (`409 Conflict`) — the route rule
  must be cleared (or updated to point elsewhere) first. Terraform's
  dependency graph should handle this automatically on `destroy`, but worth
  confirming in `terraform plan`/`destroy` output that the route table
  update happens before the IGW deletion, not after
- Default route table / security list IDs come back in the VCN create
  response — useful for referencing without a separate data lookup if not
  creating custom ones