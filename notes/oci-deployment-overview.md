# OCI Deployment Overview (Story 1.8)

## Summary
(Fill in at 1.8.6.)

## Concepts
(1.8.1: Always Free limits, shapes, networking, image delivery.)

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
- How is the app exposed, and who can reach it?
- Placeholder DB password, `production` entrypoint, client-only Chroma: needed for deployment?

## Status
1.8.1 in progress.
