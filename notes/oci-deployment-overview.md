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

### Image delivery options
- Image sizes from 1.7: 3.17 GB (app) and 3.29 GB, built on x86_64 in WSL2.
- Build on the VM: not realistic on 1 GB RAM and 1/8 OCPU. The CPU-torch build took about 19 minutes on the dev machine in 1.7.2.
- OCIR (OCI Container Registry): `docker login <region-key>.ocir.io`, tag, `docker push` from the dev machine, then the same login and `docker pull` on the VM. Oracle's product page says there is no additional charge for the service, only storage at Object Storage (Standard) rates. Not confirmed: whether OCIR storage counts against the 20 GB Always Free Object Storage allotment.
- `docker save | ssh ... docker load`: no registry and no new IAM policy, but about 3.2 GB over the VM's internet link (up to 50 Mbps), so roughly 8 to 9 minutes at best (my calculation, not measured).

### LLM location
- Ollama's library lists llama3.2 (3B) at about 2.0 GB to download (seen in mirrors of the Ollama README; verify at ollama.com/library/llama3.2). That cannot run on a 1 GB instance, but fits in A1's 12 GB.
- Options: (a) local Ollama on A1.Flex if capacity is obtained, (b) a remote Ollama (e.g. the dev machine) reached over the network, (c) a hosted model added as a new provider under `eai/llm/providers/`, (d) retrieval-only on E2.1.Micro.

## Setup
(1.8.2.)

## Implementation
(1.8.3 and 1.8.4.)

## Decisions
| Question | Options | Provisional choice | Reason | Confirmed in |
|---|---|---|---|---|
| Shape | E2.1.Micro (have it) vs A1.Flex (12 GB, never had capacity) | Keep E2 for 1.8.2 measurements; decide go/no-go from measured RAM | Free, available now, but 1 GB is the open risk | 1.8.2 |
| LLM location | Local on A1, remote Ollama, hosted provider, retrieval-only | Undecided; depends on the shape result | llama3.2 cannot run in 1 GB | 1.8.2 |
| Image delivery | Build on VM, OCIR, save/load over SSH | OCIR, with save/load as fallback | Build on the VM is too slow; OCIR pull is in-region | 1.8.2 |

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
