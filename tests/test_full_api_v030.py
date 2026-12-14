"""Comprehensive v0.3.0 HTTP API & Autonomous Goal Runner Integration Test Suite."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from backend.api.server import app


def run_all() -> None:
    passed = 0
    with TestClient(app) as client:
        # 0. Instant health check
        assert client.get("/api/health").status_code == 200
        # 1. System status
        r = client.get("/api/system/status")
        assert r.status_code == 200 and r.json()["version"] == "0.3.1", r.text
        passed += 1
        print("[PASS] GET /api/system/status (v0.3.0)")

        # 2. Preferences GET + PUT roundtrip
        r = client.get("/api/preferences")
        assert r.status_code == 200
        prefs = r.json()
        r2 = client.put("/api/preferences", json=prefs)
        assert r2.status_code == 200
        passed += 1
        print("[PASS] GET & PUT /api/preferences")

        # 3. Encrypted Secrets Vault save
        r = client.post("/api/secrets", json={"ref": "test.integration.key", "value": "secret-val-123"})
        assert r.status_code == 200 and r.json()["saved"] is True
        passed += 1
        print("[PASS] POST /api/secrets (Fernet vault)")

        # 4. Live AI Chat (offline deterministic provider)
        r = client.post(
            "/api/chat",
            json={
                "provider_id": "local_deterministic",
                "model": "deterministic-planner-v1",
                "messages": [{"role": "user", "content": "Build a launch checklist"}],
            },
        )
        assert r.status_code == 200 and "Offline Deterministic Mode" in r.json()["reply"]
        passed += 1
        print("[PASS] POST /api/chat")

        # 5. Autonomous Goal Runner (non-URL report + independent quality verification)
        r = client.post(
            "/api/agent/run-goal",
            json={"goal": "Generate a verified Q4 product release plan", "auto_approve": True, "headless": True},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        task_id = body["task"]["task_id"]
        final_state = body["task"]["state"]
        for _ in range(30):
            all_tasks = client.get("/api/tasks").json()["tasks"]
            match = next((t for t in all_tasks if t["task_id"] == task_id), None)
            if match and match["state"] in ("Completed and verified", "Failed"):
                final_state = match["state"]
                break
            time.sleep(0.1)
        assert final_state == "Completed and verified", f"Expected Completed and verified, got {final_state}" 
        passed += 1
        print("[PASS] POST /api/agent/run-goal (Autonomous plan + execute + quality verify)")

        # 6. Browser detection & profile listing
        assert client.get("/api/browsers/detect").status_code == 200
        assert client.get("/api/browsers/profiles").status_code == 200
        passed += 1
        print("[PASS] GET /api/browsers/detect & /api/browsers/profiles")

        # 7. Tools, Agents, Projects, Tasks, Audit
        for ep in ("/api/tools", "/api/agents", "/api/projects", "/api/tasks", "/api/audit"):
            resp = client.get(ep)
            assert resp.status_code == 200, f"{ep} failed: {resp.text}"
        passed += 1
        print("[PASS] GET /api/tools, /agents, /projects, /tasks, /audit")

        # 8. Workspace scoped file browser & path traversal defense
        r = client.get("/api/files/list")
        assert r.status_code == 200 and len(r.json()["items"]) > 0
        r_read = client.get("/api/files/read", params={"path": "requirements.txt"})
        assert r_read.status_code == 200 and "fastapi" in r_read.json()["content"].lower()
        r_block = client.get("/api/files/read", params={"path": "../../../etc/passwd"})
        assert r_block.status_code == 403
        passed += 1
        print("[PASS] GET /api/files/list, /api/files/read & traversal block (403)")

        # 9. Emergency stop & clear cycle
        r = client.post("/api/emergency-stop")
        assert r.status_code == 200 and r.json()["emergency_stop"] is True
        r_blocked = client.post("/api/agent/run-goal", json={"goal": "Should be blocked"})
        assert r_blocked.status_code == 403
        r_clear = client.post("/api/emergency-stop/clear")
        assert r_clear.status_code == 200 and r_clear.json()["emergency_stop"] is False
        passed += 1
        print("[PASS] POST /api/emergency-stop, block enforcement (403), & clear")

        # 10. Controlled test portal endpoints
        assert client.get("/test-portal").status_code == 200
        assert "CONTROLLED_PORTAL_EXPORT_OK" in client.get("/test-portal/download").text
        passed += 1
        print("[PASS] GET /test-portal & /test-portal/download")

    print(f"\n=== FULL API INTEGRATION SUITE: {passed} PASSED, 0 FAILED ===")


if __name__ == "__main__":
    run_all()
