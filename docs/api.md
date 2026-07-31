# API

## Endpoints

- `GET /health`
- `POST /v1/agent/run`

## Request

```json
{
  "prompt": "Plan a workflow for onboarding analysts with audit logging.",
  "auto_approve": false
}
```

## Response notes

The response returns status, final answer, step records, approvals, audit events, and elapsed time.
