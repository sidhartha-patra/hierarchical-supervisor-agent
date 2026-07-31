# Threat Model

## Threats

- user tries to override supervisor instructions
- malicious evidence card attempts instruction hijacking
- urgent language pressures unsafe delegation
- export path escape attempts

## Mitigations

- prompt inspection
- evidence quarantine
- path confinement to `runtime-output`
- approval requirement for high-risk writes
- bounded rounds and time budgets
