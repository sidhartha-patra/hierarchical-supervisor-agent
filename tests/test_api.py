from __future__ import annotations

from fastapi.testclient import TestClient

from hierarchical_supervisor_agent.api import create_app


def test_health_endpoint_lists_worker_capabilities() -> None:
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    assert "research_worker" in response.json()["tools"]


def test_run_endpoint_executes_supervisor_flow() -> None:
    client = TestClient(create_app())
    response = client.post(
        "/v1/agent/run",
        json={"prompt": "Plan an analyst onboarding workflow with approvals."},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert "delegated tasks" in payload["final_answer"].lower()
