# OCI Deployment Overview (Story 1.8)

## Summary
(Fill in at 1.8.6.)

## Concepts
### Always Free compute (Oracle docs, page last modified 2026-06-12)
- VM.Standard.E2.1.Micro (AMD, x86_64): up to 2 instances, 1/8 OCPU (burstable), 1 GB RAM, up to 50 Mbps internet bandwidth, one availability domain only.
- VM.Standard.A1.Flex (Arm): 2 OCPUs and 12 GB total, flexible across one or two instances. The Oracle Linux Cloud Developer image needs 8 GB on A1.
- Storage: 200 GB combined boot and block volume, 5 backups. The docs give the minimum boot volume as 47 GB in one section and 50 GB in another; check the Console value.
- Outbound data transfer: 10 TB per month.
- Idle reclamation: an instance is idle if, over 7 days, CPU (95th percentile) is below 20% and network is below 20% (memory below 20% applies to A1 only). Idle Always Free instances may be reclaimed.
- "Out of host capacity" is described as temporary; the docs list upgrading to Pay as You Go as an option, with charges only above the Always Free limits.

### Implications to test in 1.8.2 (not yet measured)
- 1 GB RAM and 1/8 OCPU is very small for torch, sentence-transformers, a reranker and Chroma together.
- A mostly idle demo instance fits the idle definition and could be reclaimed.
- E2 is x86_64, so the current image works as built; A1 would need an arm64 build.

## Setup
(1.8.2.)

## Implementation
(1.8.3 and 1.8.4.)

## Decisions
| Question | Options | Provisional choice | Reason | Confirmed in |
|---|---|---|---|---|

## Test Results
(1.8.5.)

## Known Limitations
(1.8.6.)

## Open Questions
- Does the full stack fit in 1 GB RAM on VM.Standard.E2.1.Micro?
- Where does the LLM run?
- How does the image reach the VM?
- x86_64 (E2) vs arm64 (A1): any wheel or image problems?
- Would a mostly idle demo be reclaimed under the 7-day idle rule, and is a Pay as You Go upgrade worth it?
- Is retrying A1.Flex (12 GB) worth it, on the free account or after a PAYG upgrade?
- How is the app exposed, and who can reach it?
- Placeholder DB password, `production` entrypoint, client-only Chroma: needed for deployment?

## Status
1.8.1 in progress.
