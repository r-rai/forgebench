"""In-process offline smoke tests for ForgeBench walking skeleton."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.main import app


def test_health_and_seeded_contracts() -> None:
    client = TestClient(app)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["repo"] == "pallets/click"

    tasks = client.get("/api/tasks")
    assert tasks.status_code == 200
    body = tasks.json()
    assert len(body["tasks"]) >= 2

    gen = client.post("/api/factory/generate", json={"dimension": "constraints", "demoMode": True})
    assert gen.status_code == 200
    assert gen.json()["validation"]["oracleReward"] == 1.0

    # Eval replays only a real recorded MiniMax run (200); with none it is an explicit 409.
    first = body["tasks"][0]
    ev = client.post("/api/eval/run", json={"taskId": first["taskId"], "demoMode": True})
    if first["minimaxReward"] is None:
        assert ev.status_code == 409
    else:
        assert ev.status_code == 200
        assert ev.json()["reward"] == first["minimaxReward"]
