# OCI Compute — Always Free Ampere A1 Instance + SSH Access

## Concepts

### Shape: VM.Standard.A1.Flex (Ampere A1)
- Arm-based (Ampere) flexible compute shape — OCPU and memory are independently configurable, unlike fixed shapes.
- Always Free allocation (as of this writing): **2 OCPUs / 12 GB memory total** across all A1 instances in the tenancy. This was recently halved from the previous 4 OCPU / 24 GB allowance.
- Minimum boot volume size: 47 GB, regardless of shape. Tenancy includes 200 GB Always Free block storage total.
- Available in the tenancy home region (ours: ap-sydney-1) in any availability domain.

### Boot image
- Decision: **Ubuntu** (LTS), for consistency with the existing WSL2/Docker Ubuntu-based dev workflow from Stories 1-3.
- SSH login user: **`ubuntu`** for Canonical Ubuntu images (confirmed in lab), `opc` for Oracle Linux images.

### SSH key strategy — distinct from IAM signing key
Two separate key pairs are in play, serving different purposes:

| Key pair | Purpose | Location |
|---|---|---|
| `~/.oci/oci_api_key.pem` (+ public) | IAM API signing key — authenticates OCI CLI/Terraform calls to the OCI control plane | Set up in Story 0.5 |
| `~/.ssh/oci_capstone_compute` (+ `.pub`) | OS-level SSH login to the compute instance itself | Generated in 0.7.2 lab (ed25519) |

The SSH public key must be supplied **at instance launch** (Console "Add SSH keys" step, or `metadata.ssh_authorized_keys` via CLI/Terraform) — it cannot be added after the instance exists through normal instance settings.

### Networking — ties into Story 0.6
- Instance provisioned into the existing `capstone-public-subnet` (part of `capstone-vcn`, built in Story 0.6).
- Security List (`capstone-public-sl`) allows SSH/22 ingress from `0.0.0.0/0`.
- **Decision (confirmed in 0.7.2 lab):** kept at `0.0.0.0/0`. IP-scoped ingress (`<ip>/32`) was tested and confirmed functional — SSH access worked correctly when scoped — but reverted since our ISP assigns a dynamic IP, making static scoping unreliable long-term (would risk self-lockout on IP reassignment, recoverable only via Console). Access control relies on SSH key-based auth instead. Revisit if a static IP, VPN, or bastion-host pattern becomes available.

## Lab Runbook (0.7.2)

### Console UI bugs encountered — worked around via CLI
The OCI Console's Create Instance flow would not honor the Ubuntu image selection — it repeatedly reverted to **Oracle Linux 9** on the Review screen regardless of using the featured-OS button or the full "Change Image" -> Platform Images -> Canonical Ubuntu picker, across two independent fresh attempts. Shape correctly took 2 OCPU/12 GB on the second attempt, but image selection never stuck. Root cause not identified (possibly a shape/image interdependency reset, possibly a Console session bug) — not investigated further since a clean workaround existed.

**Also noted:** Shielded Instance options (Secure Boot, Measured Boot, TPM) were all greyed out/unavailable for the Ubuntu aarch64 + A1.Flex + ap-sydney-1 combination — feature not exposed for this image/shape/region combo. Proceeded without Shielded Instance.

**Workaround: provisioned via OCI CLI instead of Console**, which correctly respected the specified image OCID every time — confirms the bug was Console-UI-specific, not account/permission-related.

### Ampere A1 (aarch64) capacity constraint — real, encountered organically
Attempting to launch `VM.Standard.A1.Flex` (2 OCPU/12GB, and also tested at 1 OCPU/6GB) via CLI consistently returned:
```
ServiceError: "code": "InternalError", "message": "Out of host capacity."
```
This is a well-documented, widespread Always Free A1 limitation — Ampere capacity in most OCI regions is heavily oversubscribed. No other availability domain existed in ap-sydney-1 to try. Region switching was considered and rejected (would orphan the existing region-specific VCN/subnet from Story 0.6).

**Resolution:** built `scripts/wait-for-a1-capacity.sh`, a retry-loop launcher that polls on a delay and distinguishes three transient, retryable failure modes encountered in practice:
- `InternalError` / "Out of host capacity" (A1-specific, ~60s backoff)
- `TooManyRequests` (429 rate-limit from repeated launch attempts, ~120s backoff)
- Network-level `RequestException` / connection timeout (~30s backoff)
- Any other/unrecognized error retries up to 3 times before stopping for manual review, rather than hard-failing immediately — since three genuinely different transient error types were seen in a single session.

The script's shape/image config is parameterized into an **ACTIVE block** and a commented-out **DISABLED block**, so it can launch either shape without rewriting the whole script — just comment/uncomment the relevant block.

**Given A1 capacity did not free up during the session, actually provisioned and tested against the fallback Always Free shape: `VM.Standard.E2.1.Micro`** (x86, fixed shape — 1 OCPU/1GB, AMD EPYC 7551) instead. This shape had immediate capacity availability (succeeded on attempt #1). Confirmed genuinely Always Free via `"free-tier-retained": "true"` in the instance metadata. `scripts/wait-for-a1-capacity.sh` remains reusable for a future A1 attempt — just re-enable the A1 block.

### End-to-end verification performed (against `capstone-compute-01-e2micro`)
- SSH access confirmed: `ssh -i ~/.ssh/oci_capstone_compute ubuntu@<public_ip>` — connected successfully, Ubuntu 24.04.4 LTS confirmed, `ubuntu` login user confirmed correct.
- Security List IP-scoping tested: scoped SSH ingress to a specific `/32` source, confirmed SSH still worked, then reverted to `0.0.0.0/0` (see Networking decision above).
- CLI cross-check commands validated as a reliable verification pattern (`oci compute instance list` / `get`) — same pattern to be used in `scripts/verify-oci-infra.sh` for 0.7.5.
- Clean teardown confirmed: `oci compute instance terminate --preserve-boot-volume false` — instance and its 47GB boot volume both reached `TERMINATED`, no orphaned resources left behind (verified via `oci compute instance list` + `oci bv boot-volume list` after allowing time for the async termination to complete — note: checking immediately after `terminate` shows `TERMINATING`/`AVAILABLE` still, this is expected async behavior, not a fault).

### Minor follow-up noted, not blocking
`oci` CLI prints a recurring warning about appending an `OCI_API_KEY` label line to `~/.oci/oci_api_key.pem` for a minor security/labeling improvement. Not addressed yet — small housekeeping item for later.

## Terraform Preview (for 0.7.3)
- Resource: `oci_core_instance`, shape `VM.Standard.A1.Flex` (target — pending capacity) with explicit `shape_config` (ocpus/memory). Given the capacity constraint found in the lab, 0.7.3 may need to either retry-loop `terraform apply` similarly, or provision E2.1.Micro as the Terraform-managed shape with A1 as a documented future upgrade path — decision deferred to 0.7.3.
- SSH public key passed via the `metadata` block (`ssh_authorized_keys`), sourced from a variable pointing at the public key file path — private key never committed.
- Boot image OCID looked up via `data.oci_core_images` rather than hardcoded, to avoid staleness (confirmed image OCIDs are region- and shape-specific — separate aarch64 vs x86_64 image families exist even for the same "Canonical Ubuntu 24.04" name).
- Security List SSH ingress stays at `0.0.0.0/0` per the confirmed decision above.

## Status
0.7.1 (Study) and 0.7.2 (Lab) complete. Successfully provisioned, SSH-accessed, security-tested, and cleanly tore down a compute instance end-to-end (via E2.1.Micro, with A1.Flex blocked on regional capacity — retry tooling in place for a future attempt). Ready for 0.7.3 (Build/Terraform).

## Always Free Compute Capacity Reference (checked 2026-08-19)

Confirmed current Always Free compute allocation for the tenancy:
- **Up to 2x VM.Standard.E2.1.Micro** (1 OCPU/1GB each, x86/AMD) — separate pool from A1, one AD only, capacity generally available (no issues encountered).
- **Up to 2 OCPUs / 12 GB total in VM.Standard.A1.Flex** (Arm) — can be one 2/12 instance or split into two 1/6 instances; capacity-constrained in ap-sydney-1 as documented above.
- **Hard ceiling: 200 GB total Always Free block storage**, 47 GB minimum boot volume per instance regardless of shape — caps total instance count at 4 (e.g. 2x Micro + 2x A1 split), since a 5th would exceed the storage budget.

**Realistic current footprint:** 2x E2.1.Micro (reliable) + 1x A1.Flex up to 2/12 (capacity-blocked for now). A second E2.1.Micro is a genuine option for a lightweight second tier (e.g. reverse proxy in front of the main app instance) without waiting on A1 capacity — relevant to revisit for Stage 8 (API Gateway & Microservices) planning, where a real multi-instance split becomes more clearly motivated by the stage's own requirements rather than done pre-emptively here.

## Private Subnet — decision (deferred, revisit trigger defined)
Not adding a private subnet/NAT Gateway yet. Current single-instance, single-tier design has nothing that needs isolating behind a proxy. Revisit trigger: the moment a second instance is provisioned in a genuine backend role (e.g. the second E2.1.Micro as a reverse-proxy tier, with app/data moved behind it) — at that point, move the backend instance to a new private subnet, add a NAT Gateway for its outbound access, and use OCI's free Bastion service for admin SSH instead of a public IP. Natural fit for Stage 7 (Auth & Security) or Stage 8 (API Gateway & Microservices) if not done sooner.

## Second E2.1.Micro — prepared, not launched
A second Always Free E2.1.Micro instance was scoped as a future option (e.g. reverse-proxy tier) but not launched during 0.7.2 — kept as a documented, ready-to-run command for whenever it's actually needed. Display name is a single variable at the top so a different second-instance name can be swapped in by commenting/uncommenting one line and re-running:

```bash
# ---- Display name: pick ONE, comment out the other ----
DISPLAY_NAME="capstone-compute-02-e2micro-proxy"   # ACTIVE — default: reverse-proxy tier role
# DISPLAY_NAME="capstone-compute-02-e2micro-alt"   # DISABLED — swap in for an alternate purpose/name

oci compute instance launch \
  --compartment-id ocid1.compartment.oc1..aaaaaaaaey7kby5xx77m5jlsirtfyrk4uwbk44mux4h5mbt4ucoobkrxk2oa \
  --availability-domain "puET:AP-SYDNEY-1-AD-1" \
  --shape "VM.Standard.E2.1.Micro" \
  --image-id ocid1.image.oc1.ap-sydney-1.aaaaaaaaustl2qekww3ncun5bnb2qdz3pu42gb2r4k5ugzxrtsu3mkk65ura \
  --subnet-id ocid1.subnet.oc1.ap-sydney-1.aaaaaaaapvsjvncfjbtdvtrjqem6kjqk3uvlyod2suhdydecbxg55ew6r6la \
  --assign-public-ip true \
  --display-name "$DISPLAY_NAME" \
  --metadata '{"ssh_authorized_keys": "'"$(cat ~/.ssh/oci_capstone_compute.pub)"'"}' \
  --wait-for-state RUNNING
```

To switch which name gets used: comment out the current `DISPLAY_NAME` line, uncomment the other, then re-paste/re-run the block. Add further alternates the same way (additional commented `DISPLAY_NAME=` lines) as new naming needs come up.

## Build (0.7.3) — Terraform

`infra/oci/main.tf` extended with `oci_core_instance.capstone_compute`, parameterized via new variables in `variables.tf` (`instance_shape`, `instance_shape_config`, `instance_image_id`, `ssh_public_key_path`, `instance_display_name`) and exposed via new outputs in `outputs.tf` (`instance_id`, `instance_public_ip`, `instance_shape`).

**Shape decision:** Terraform-manages `VM.Standard.E2.1.Micro` by default (reliable capacity, matches the 0.7.2 lab validation), not `VM.Standard.A1.Flex`. The `shape_config` block is present in `main.tf` but commented out, since it only applies to flexible shapes — switching to A1 later is a documented one-line variable override (`instance_shape`, `instance_shape_config`, `instance_image_id` in `terraform.tfvars`) plus uncommenting that block, no structural rewrite needed.

**Provider quirk found:** the `oci_core_instance` resource's `source_details` block expects `source_id` for the image OCID, not `image_id` (the latter caused a `terraform validate` error — "Unsupported argument"). `image_id` is used elsewhere in the OCI provider (e.g. data sources) but not here.

**Applied successfully** — `terraform apply` created the instance in 35s with zero capacity issues (as expected for E2.1.Micro). `terraform plan` output showed exactly `1 to add, 0 to change, 0 to destroy` before applying — confirms the new instance is fully additive, no drift or side effects on the existing compartment/VCN/subnet/security-list resources from Stories 0.5/0.6.

**Verification performed:**
- SSH confirmed against the Terraform-provisioned instance (`ubuntu@<terraform output instance_public_ip>`), using the same key from 0.7.2.
- Idempotency confirmed: `terraform plan` immediately after apply shows "No changes. Your infrastructure matches the configuration."
- Security List SSH ingress unchanged at `0.0.0.0/0`, consistent with the 0.7.2 decision (dynamic ISP IP makes static scoping impractical).

**Instance details (this apply):** `capstone-compute-01`, shape `VM.Standard.E2.1.Micro`, public IP `152.69.169.244` (point-in-time — Always Free instance IPs aren't guaranteed stable across a stop/start), OCID `ocid1.instance.oc1.ap-sydney-1.anzxsljrnz2qhcicbyqadrujmhwd3c7r7p3elckh4myloxs2xxnue7ssk3ka`.

**Makefile targets added** (`compute-output`, `compute-ssh`), matching the existing `oci-plan`/`oci-apply`/`oci-output` pattern from 0.5.4:
- `compute-ssh` wraps the SSH command + `terraform output -raw instance_public_ip` lookup into one command — no more copy-pasting the IP.
- `compute-output` prints instance ID/public IP/shape. **Gotcha found:** `terraform output <name1> <name2> <name3>` is invalid — the command only accepts zero args (show all) or exactly one. Fixed by calling `terraform output -raw <name>` once per value inside the recipe rather than passing multiple names to a single call. Worth remembering for any future Makefile target that wraps multiple Terraform outputs.

## Status
0.7.1 (Study), 0.7.2 (Lab), and 0.7.3 (Build) complete. Compute instance is now Terraform-managed and reproducible on `VM.Standard.E2.1.Micro`. **Final decision: not pursuing A1.Flex further** — Always Free A1 capacity was unavailable in ap-sydney-1 throughout this Story, and no follow-up is planned. E2.1.Micro is the accepted long-term shape for this instance; the Terraform stays structurally ready for A1 (variables/shape_config in place, commented out) purely as a documented option, not tracked work. Ready for 0.7.5 (Test) — note 0.7.4 is a second Build sub-task per the 7-sub-task Story template, scope TBD/may not apply here depending on how this Story's sub-tasks were laid out.
