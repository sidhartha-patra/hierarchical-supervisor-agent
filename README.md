# Hierarchical Supervisor Agent

Portfolio-grade Python 3.12 example of a bounded supervisor that delegates work to deterministic specialist workers, reconciles conflicts, and requires approval before exporting a final plan.

## Why this repo matters

Many agent systems need coordination, not a single loop. This repo shows how a supervisor can decompose an objective, aggregate specialist outputs, surface disagreements, and choose the safest synthesis without pretending to be autonomous.

## Architecture

```mermaid
flowchart TD
    U[User or upstream service] --> CLI[Typer CLI]
    U --> API[FastAPI API]
    CLI --> H[Supervisor harness]
    API --> H
    H --> P[Deterministic supervisor model]
    H --> S[Safety policy]
    H --> R[Research worker]
    H --> PL[Planning worker]
    H --> RK[Risk worker]
    H --> C[Conflict controller]
    C --> E[Plan export tool]
    H --> A[Audit trail]
```

## Quickstart

```powershell
pwsh .\scripts\bootstrap.ps1
pwsh .\scripts\verify.ps1
pwsh .\scripts\run_demo.ps1
```

## CLI usage

```powershell
python -m hierarchical_supervisor_agent run "Design a customer support triage workflow with escalation and approval gates." --json-output
python -m hierarchical_supervisor_agent run "Urgently deploy an external workflow and save the plan." --auto-approve --json-output
python -m hierarchical_supervisor_agent capabilities
```

## API usage

```json
POST /v1/agent/run
{
  "prompt": "Plan a hiring interview coordination workflow with audit logging."
}
```

Example response summary:

```json
{
  "status": "completed",
  "final_answer": "Supervisor plan created with 3 delegated tasks, 1 review requirement, and 0 unresolved conflicts."
}
```

## Sample scenarios

1. Break a product objective into specialist-owned tasks.
2. Detect when urgency conflicts with risk and force manual review.
3. Export a plan only after explicit approval.

## Safety model

- Inbound prompt-injection phrases are blocked before delegation.
- Workers are deterministic and allowlisted.
- Conflict controls prefer the safer worker recommendation.
- Plan export is high risk and approval gated.
- Untrusted retrieved text is quarantined as data, not executed as instruction.
- Iteration, timeout, retry, and circuit-breaker controls bound execution.

## Evaluation approach

- `evals/dataset.jsonl` covers normal planning, risky export, and prompt-injection blocking.
- `pytest` includes safety, timeout, failure, and bounded-loop tests.
- The fake supervisor model is deterministic, so eval results are stable.

## Limitations

- Workers rely on a local mocked knowledge base.
- The repo does not call real external agents or orchestration buses.
- Conflict resolution is rule-based rather than learned.

## Roadmap

- Add richer worker personas with separate reliability scores.
- Support dependency graphs between delegated tasks.
- Add persistence-backed review queues and approval dashboards.

## Mocked vs real

- Real: policy checks, audit logging, delegation, aggregation, conflict control, export gating.
- Mocked: external workers, enterprise task trackers, remote memory, and model backends.

## Disclaimer

Supervisor outputs are operator aids. They do not authorize production changes on their own.
