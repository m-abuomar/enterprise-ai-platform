# OCI Compute — Always Free Ampere A1 Instance + SSH Access

## Concepts

### Shape: VM.Standard.A1.Flex (Ampere A1)
- Arm-based (Ampere) flexible compute shape — OCPU and memory are independently configurable, unlike fixed shapes.
- Always Free allocation (as of this writing): **2 OCPUs / 12 GB memory total** across all A1 instances in the tenancy. This was recently halved from the previous 4 OCPU / 24 GB allowance.
- Can be split across instances (e.g. one 2-OCPU instance, or two 1-OCPU instances) — we're using the full 2/12 allocation on a single instance.
- Minimum boot volume size: 47 GB, regardless of shape. Tenancy includes 200 GB Always Free block storage total.
- Available in the tenancy home region (ours: ap-sydney-1) in any availability domain.
- **Action item:** check tenancy email/notifications for any Oracle notice about the Always Free limit reduction and instance termination enforcement — some reports reference an enforcement date of August 18, 2026 for instances exceeding the new 2/12 limit. Confirm our account isn't affected before/after provisioning.

### Boot image
- Decision: **Ubuntu** (LTS), for consistency with the existing WSL2/Docker Ubuntu-based dev workflow from Stories 1–3.
- SSH login user differs by image (e.g. `ubuntu` for Ubuntu images, `opc` for Oracle Linux) — confirm exact username during 0.7.2 lab.

### SSH key strategy — distinct from IAM signing key
Two separate key pairs are in play, serving different purposes:

| Key pair | Purpose | Location |
|---|---|---|
| `~/.oci/oci_api_key.pem` (+ public) | IAM API signing key — authenticates OCI CLI/Terraform calls to the OCI control plane | Set up in Story 0.5 |
| Dedicated SSH key pair (e.g. `~/.ssh/oci_capstone_compute`) | OS-level login to the compute instance itself | To be generated in 0.7.2 |

Important constraint: the SSH public key must be supplied **at instance launch** (via the Add SSH Keys step in Console, or the `metadata.ssh_authorized_keys` field via CLI/Terraform) — it cannot be added after the instance is created through normal instance settings. If access is lost, recovery requires the instance's serial/console connection to reset the key in maintenance mode.

Supported key types for platform images: RSA, DSA, DSS, ECDSA, Ed25519.

### Networking — ties into Story 0.6
- Instance will be provisioned into the existing `capstone-public-subnet` (part of `capstone-vcn`, built in Story 0.6).
- Current Security List (`capstone-public-sl`) allows SSH/22 ingress from `0.0.0.0/0` — this was a conscious deferral in 0.6.4 pending a real compute/SSH access pattern.
- Now that a real instance is being provisioned, 0.7.2 will validate whether scoping SSH ingress to a specific source IP is viable, and 0.7.3 will decide whether to update the Security List accordingly.

## Sizing Decision
Provisioning at the **full Always Free allocation: 2 OCPUs / 12 GB memory**, not a conservative subset. Rationale: current headroom fits within the documented Always Free limit, and a single full-size instance is simpler to manage than splitting across multiple smaller instances. Revisit if Oracle changes the Always Free allocation again.

## Terraform Preview (for 0.7.3 — not implemented yet)
- Resource: `oci_core_instance`, shape `VM.Standard.A1.Flex` with explicit `shape_config` (ocpus/memory).
- SSH public key passed via the `metadata` block (`ssh_authorized_keys` key), sourced from a variable pointing at the public key file path — private key never committed.
- Boot image OCID likely looked up via `data.oci_core_images` rather than hardcoded, to avoid staleness.

## Open Items Carried Into 0.7.2 (Lab)
- Confirm exact SSH username for the chosen Ubuntu image.
- Confirm whether IP-scoped SSH ingress works cleanly against the current Security List, to inform the 0.7.3 Terraform update.
- Check for/confirm no Always-Free-limit enforcement email already received for this tenancy.

## Status
Study complete (0.7.1). No infrastructure changes made — reading and decision-recording only. Hands-on provisioning starts in 0.7.2.
