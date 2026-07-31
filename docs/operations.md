# Operations

## Local commands

- `pwsh .\scripts\bootstrap.ps1`
- `pwsh .\scripts\verify.ps1`
- `pwsh .\scripts\run_demo.ps1`

## Runtime outputs

Approved exports are written only to `runtime-output\`.

## Recovery

If a worker repeatedly fails, the harness stops and returns a safe failure instead of guessing.
