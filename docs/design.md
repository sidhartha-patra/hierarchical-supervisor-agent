# Design

## Product intent

Demonstrate a small but serious supervisor pattern: delegate to specialists, aggregate evidence, and resolve disagreements conservatively.

## Minimal vertical slice

- Runnable CLI and FastAPI endpoint.
- Deterministic worker delegation.
- Approval-gated export path.
- Audit trail with trace IDs.
- Offline eval runner and regression tests.

## Distinctiveness

This repo is about **hierarchy**. Workers do not debate as peers and do not swarm; they report upward to a single coordinating authority.
