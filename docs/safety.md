# Safety

## Main risks

- unsafe delegation under urgency
- context loss during aggregation
- prompt injection inside retrieved evidence
- exporting a plan without human consent

## Controls

- allowlisted worker tools with explicit capability metadata
- prompt-injection detection on the inbound request
- malicious evidence quarantine
- approval gate on the export capability
- bounded refinement rounds
- retries plus circuit breaker for flaky workers

## Data handling

All data stays local. The knowledge pack is mocked and static.
