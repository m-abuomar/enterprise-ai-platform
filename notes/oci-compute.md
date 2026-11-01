# OCI Compute — Always Free Instance + SSH Access

Story 0.7 of the AI Transformation capstone plan (Epic 0 — Cloud Foundations). Covers provisioning, SSH access, and IaC management of the project's primary compute instance.

## Summary

Originally scoped for **VM.Standard.A1.Flex** (Ampere, 2 OCPU/12GB Always Free). Due to persistent Always Free A1 capacity unavailability in ap-sydney-1 throughout this Story, **the final, accepted shape is `VM.Standard.E2.1.Micro`** (x86, 1 OCPU/1GB). This is a deliberate, documented decision — not a temporary workaround — and no further pursuit of A1 is planned. The Terraform remains structurally ready for A1 if capacity conditions ever change, but that path is not tracked as open work.

## Concepts

### Shapes considered
- **VM.Standard.A1.Flex** (Ampere, Arm/aarch64) — flexible shape, OCPU/memory independently configurable. Always Free allocation: 2 OCPUs / 12 GB total across all A1 instances in the tenancy (reduced from a prior 4 OCPU / 24 GB allowance). Capacity in ap-sydney-1 proved unavailable throughout this Story — a widely-reported, tenancy-independent Always Free limitation, not specific to this account.
- **VM.Standard.E2.1.Micro** (x86/AMD, fixed shape) — 1 OCPU / 1 GB, AMD EPYC 7551. Up to 2 of these allowed under Always Free, separate pool from A1. Capacity reliably available.
- Both shapes require a minimum 47 GB boot volume; tenancy has 200 GB Always Free block storage total, capping total instance count at 4 regardless of shape mix.

### Boot image
- **Canonical Ubuntu 24.04**, for consistency with the existing WSL2/Docker Ubuntu-based dev workflow. SSH login user: **`ubuntu`**.
- Image OCIDs are architecture- and shape-specific — separate x86_64 and aarch64 image families exist even for the identical OS/version name. Confirmed via `oci compute image list --shape <shape>`.

### SSH key strategy — distinct from IAM signing key
Two separate key pairs, different purposes:

| Key pair | Purpose |
|---|---|
| `~/.oci/oci_api_key.pem` (+ public) | IAM API signing key — authenticates OCI CLI/Terraform to the OCI control plane (Story 0.5) |
| `~/.ssh/oci_capstone_compute` (+ `.pub`) | OS-level SSH login to the compute instance (ed25519, generated in 0.7.2) |

The SSH public key must be supplied **at instance launch** (Console "Add SSH keys," or `metadata.ssh_authorized_keys` via CLI/Terraform) — cannot be added afterward through normal instance settings.

### Networking — ties into Story 0.6
- Instance lives in the existing `capstone-public-subnet` (part of `capstone-vcn`, Story 0.6).
- Security List (`capstone-public-sl`) allows SSH/22 ingress from `0.0.0.0/0`.

## Decisions

| Decision | Outcome | Rationale |
|---|---|---|
| Compute shape | **VM.Standard.E2.1.Micro** (not A1.Flex) | A1 capacity unavailable throughout the Story; final, no further A1 pursuit planned |
| Boot image | Canonical Ubuntu 24.04 | Matches existing dev workflow |
| Security List SSH ingress | **`0.0.0.0/0`** (not IP-scoped) | IP-scoping tested and confirmed functional, but reverted — ISP-assigned dynamic IP makes static scoping unreliable long-term; access control relies on SSH key auth instead |
| Shielded Instance | **Not enabled** | Secure Boot / Measured Boot / TPM all unavailable/greyed out for the Ubuntu aarch64 + A1.Flex + ap-sydney-1 combination at the time of testing |
| Private subnet / NAT Gateway | **Deferred** | Nothing currently needs isolating behind a proxy — single-instance, single-tier design. Revisit trigger: the moment a genuine backend-role second instance is provisioned (e.g. a proxy-tier second Micro), pairing naturally with Stage 7 (Auth & Security) or Stage 8 (API Gateway & Microservices) if not done sooner. At that point: backend instance moves to a new private subnet, NAT Gateway added for its outbound access, OCI's free Bastion service used for admin SSH instead of a public IP |
| Multi-instance / multi-tier split | **Deferred** | Always Free capacity (2x E2.1.Micro + up to 2/12 A1) is too tight to usefully split into 5 separate tiers now; Docker Compose already gives logical service separation on a single instance. Revisit at Stage 7/8 when requirements actually call for it |

## Always Free Compute Capacity Reference

- Up to **2x VM.Standard.E2.1.Micro** (1 OCPU/1GB each) — reliable capacity, separate pool from A1.
- Up to **2 OCPUs / 12 GB total** in VM.Standard.A1.Flex — one 2/12 instance, or split into two 1/6.
- Hard ceiling: **200 GB total Always Free block storage**, 47 GB minimum boot volume/instance — caps total instances at 4.
- Realistic current footprint: 2x E2.1.Micro (reliable) + 1x A1.Flex (capacity-blocked). A second E2.1.Micro remains available as a documented option (e.g. reverse-proxy tier) without waiting on A1.

## Runbook

### Provision (Terraform-managed, current state)
```bash
cd infra/oci
terraform plan
terraform apply
```
Managed via `oci_core_instance.capstone_compute` in `main.tf`, parameterized by `instance_shape` (default `VM.Standard.E2.1.Micro`), `instance_shape_config` (defaulted to A1's 2 OCPU/12GB values for future use, currently unused by the fixed shape), `instance_image_id` (set in `terraform.tfvars`, no default), `ssh_public_key_path`, `instance_display_name`.

### Verify
```bash
make compute-output      # instance_id, instance_display_name, instance_public_ip, instance_shape
make oci-verify           # full infra verification, includes 3 compute-specific checks
```

### SSH access
```bash
make compute-ssh
# equivalent to:
ssh -i ~/.ssh/oci_capstone_compute ubuntu@$(cd infra/oci && terraform output -raw instance_public_ip)
```

### Manual CLI provisioning reference (used during 0.7.2 lab, bypasses Console bugs)
```bash
oci compute instance launch \
  --compartment-id <compartment_ocid> \
  --availability-domain "<AD_name>" \
  --shape "VM.Standard.E2.1.Micro" \
  --image-id <ubuntu_x86_64_image_ocid> \
  --subnet-id <public_subnet_ocid> \
  --assign-public-ip true \
  --display-name "<name>" \
  --metadata '{"ssh_authorized_keys": "'"$(cat ~/.ssh/oci_capstone_compute.pub)"'"}' \
  --wait-for-state RUNNING
```

### Retry-loop launcher (for A1 capacity, or any future retry need)
(Retired in 1.8.7; `scripts/launch-oci-instance.sh` has the same retry loop.) `scripts/wait-for-a1-capacity.sh` — configurable shape/image via labeled ACTIVE/DISABLED blocks (comment/uncomment to switch target shape). Handles three transient, retryable failure modes with distinct backoffs: "Out of host capacity" (60s), `TooManyRequests`/429 (120s), network timeout/`RequestException` (30s). Falls back to retrying unknown errors up to 3 times before stopping for manual review.

### Second E2.1.Micro (prepared, not launched)
```bash
# ---- Display name: pick ONE, comment out the other ----
DISPLAY_NAME="capstone-compute-02-e2micro-proxy"   # ACTIVE — default: reverse-proxy tier role
# DISPLAY_NAME="capstone-compute-02-e2micro-alt"   # DISABLED — swap in for an alternate purpose/name

oci compute instance launch \
  --compartment-id <compartment_ocid> \
  --availability-domain "<AD_name>" \
  --shape "VM.Standard.E2.1.Micro" \
  --image-id <ubuntu_x86_64_image_ocid> \
  --subnet-id <public_subnet_ocid> \
  --assign-public-ip true \
  --display-name "$DISPLAY_NAME" \
  --metadata '{"ssh_authorized_keys": "'"$(cat ~/.ssh/oci_capstone_compute.pub)"'"}' \
  --wait-for-state RUNNING
```

### Teardown (manual instance, not the Terraform-managed one)
```bash
oci compute instance terminate --instance-id <instance_ocid> --preserve-boot-volume false
```

## Gotchas Reference

| Issue | Symptom | Resolution |
|---|---|---|
| Console image picker bug | Selecting "Ubuntu" reverted to Oracle Linux 9 on the Review screen, across repeated fresh attempts | Provisioned via OCI CLI instead — correctly respected the specified image OCID every time. Root cause not identified (possibly shape/image interdependency reset in Console UI) |
| Shielded Instance unavailable | Secure Boot / Measured Boot / TPM all greyed out | Confirmed unavailable for Ubuntu aarch64 + A1.Flex + ap-sydney-1 combination; proceeded without |
| A1.Flex "Out of host capacity" | `ServiceError: InternalError — Out of host capacity` on every launch attempt (both 2/12 and 1/6 configs) | Well-documented, widespread Always Free constraint. No other AD available in ap-sydney-1 to try. Resolved by accepting E2.1.Micro as final shape (see Decisions) |
| `TooManyRequests` (429) | Hit during repeated retry-loop launches | Added longer (120s) backoff specifically for rate-limit responses, separate from the capacity backoff |
| Network timeout / `RequestException` | Transient CLI connection timeout, unrelated to OCI service state | Added as a third retryable case (30s backoff) in the retry-loop script |
| Terraform: `image_id` unsupported argument | `terraform validate` error on `source_details` block | Provider requires `source_id`, not `image_id`, in this block |
| `terraform output <name1> <name2>` invalid | `Error: Unexpected argument` — command only accepts 0 or 1 output name | Makefile targets call `terraform output -raw <name>` once per value instead of passing multiple names to one call |
| Missing `instance_display_name` output | No way to visually confirm a drift-test revert without checking the Console | Added `instance_display_name` to `outputs.tf` and `compute-output` Makefile target |

## Test Results (0.7.5)

- `scripts/verify-oci-infra.sh` extended with 3 compute checks (instance RUNNING, shape matches Terraform, public IP matches Terraform) — all 11 checks (8 pre-existing + 3 new) pass.
- Idempotency confirmed: `terraform plan` → "No changes" on a clean state.
- Drift detection confirmed: manual Console rename detected by `terraform plan`, reverted by `terraform apply`.
- SSH connectivity re-verified independently, post-drift-revert.
- Fail-fast guard confirmed: missing `~/.oci/config` correctly blocks `make oci-plan` with a clear error.

## Known Limitations (accepted, not resolved)

- **A1.Flex Always Free capacity unavailable** in ap-sydney-1 throughout this Story. Final decision: not pursued further. The retry-loop launcher `scripts/wait-for-a1-capacity.sh` was retired in 1.8.7; `scripts/launch-oci-instance.sh` does the same job if this is ever revisited (its A1 path is untested).
- **No automated SSH-in-CI test** — would require exposing a live public IP/port to a CI runner; out of scope for this stage of the capstone.
- Instance accumulates routine OS updates between test sessions (e.g. 70 pending updates observed at one point) — expected staleness for an intermittently-used instance, not a defect.
- Minor housekeeping item, not blocking: `oci` CLI recommends appending an `OCI_API_KEY` label line to `~/.oci/oci_api_key.pem` for a minor security/labeling improvement — not yet done.

## Status

Story 0.7 complete: 0.7.1 (Study), 0.7.2 (Lab), 0.7.3 (Build), 0.7.4 (no-op — build scope fully covered in 0.7.3), 0.7.5 (Test) all done. Compute instance is Terraform-managed, reproducible, verified via automated script, confirmed idempotent and self-healing on drift, SSH access repeatedly confirmed. 0.7.6 (Review) — this consolidation — closes out the Story.
