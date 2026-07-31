# Architecture

## Goal

Model a hierarchical multi-agent system where a supervisor coordinates specialist workers without losing safety or observability.

## Components

- **Supervisor harness**: owns lifecycle, retries, timeouts, approvals, and final synthesis.
- **Deterministic supervisor model**: decides worker order and whether a refinement round is needed.
- **Research worker**: gathers grounded evidence from a local knowledge pack.
- **Planning worker**: decomposes the objective into delegated tasks.
- **Risk worker**: flags escalation conditions, approvals, and unsafe urgency.
- **Conflict controller**: downgrades to the safer recommendation when workers disagree.
- **Plan export tool**: approval-gated write into `runtime-output`.

## Coordination pattern

1. Inspect prompt.
2. Run research, planning, and risk workers.
3. Detect conflicts such as “act immediately” versus “human review required”.
4. Run at most one refinement round in safe mode.
5. Optionally export the synthesized plan with approval.

## Failure handling

- Worker timeout -> safe failure.
- Repeated worker error -> circuit breaker.
- Prompt injection -> blocked before delegation.
- Export without approval -> blocked.
