import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_appcontrol.db"
os.environ["SCHEDULER_ENABLED"] = "false"

import asyncio
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal, Base, engine
from app.engine.state_machine import run_and_record_check
from app.main import app, seed_initial_data
from app.models import Host, Incident, ServiceCheck
from app.probes.base import ProbeResult
from app.security import decrypt_secret, encrypt_secret


@pytest.fixture(scope="module")
def client():
    async def _reset():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await seed_initial_data()

    asyncio.run(_reset())
    with TestClient(app) as c:
        yield c
    if os.path.exists("./test_appcontrol.db"):
        try:
            os.remove("./test_appcontrol.db")
        except OSError:
            pass


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_secret_encryption_roundtrip():
    ciphertext = encrypt_secret("SuperSecretWinRM!23")
    assert ciphertext and ciphertext != "SuperSecretWinRM!23"
    assert decrypt_secret(ciphertext) == "SuperSecretWinRM!23"
    assert decrypt_secret(None) is None


def test_auth_and_role_permissions(client: TestClient):
    admin_token = _login(client, settings.admin_username, settings.admin_password)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Create viewer and operator users
    r_viewer = client.post(
        "/api/users",
        headers=admin_headers,
        json={"username": "lector1", "email": "lector1@empresa.local", "password": "Password123", "role": "viewer"},
    )
    assert r_viewer.status_code == 201

    r_op = client.post(
        "/api/users",
        headers=admin_headers,
        json={"username": "operador1", "email": "operador1@empresa.local", "password": "Password123", "role": "operator"},
    )
    assert r_op.status_code == 201

    viewer_token = _login(client, "lector1", "Password123")
    op_token = _login(client, "operador1", "Password123")

    # Viewer cannot create hosts or read notification secrets config
    assert (
        client.post(
            "/api/hosts",
            headers={"Authorization": f"Bearer {viewer_token}"},
            json={"name": "PC-TEST", "host_type": "network", "address": "127.0.0.1"},
        ).status_code
        == 403
    )
    assert (
        client.get("/api/notifications/config", headers={"Authorization": f"Bearer {viewer_token}"}).status_code == 403
    )

    # Operator cannot create hosts, but can list hosts
    assert (
        client.post(
            "/api/hosts",
            headers={"Authorization": f"Bearer {op_token}"},
            json={"name": "PC-TEST", "host_type": "network", "address": "127.0.0.1"},
        ).status_code
        == 403
    )
    assert client.get("/api/hosts", headers={"Authorization": f"Bearer {op_token}"}).status_code == 200


def test_host_and_http_check_execution(client: TestClient):
    class OkHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"SERVICE_OK")

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), OkHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        admin_token = _login(client, settings.admin_username, settings.admin_password)
        headers = {"Authorization": f"Bearer {admin_token}"}

        host_res = client.post(
            "/api/hosts",
            headers=headers,
            json={
                "name": "Web-Local-Test",
                "host_type": "web",
                "address": f"http://127.0.0.1:{port}",
                "auth_type": "password",
                "secret": "mi-clave-oculta",
            },
        )
        assert host_res.status_code == 201
        host_data = host_res.json()
        assert host_data["has_secret"] is True
        assert "mi-clave-oculta" not in str(host_data)

        chk_res = client.post(
            "/api/checks",
            headers=headers,
            json={
                "name": "Health Web Local",
                "check_type": "http",
                "host_id": host_data["id"],
                "config": {"url": f"http://127.0.0.1:{port}/", "expected_status": 200, "keyword": "SERVICE_OK"},
                "interval_seconds": 30,
                "failure_threshold": 2,
            },
        )
        assert chk_res.status_code == 201
        chk_id = chk_res.json()["id"]

        run_res = client.post(f"/api/checks/{chk_id}/run", headers=headers)
        assert run_res.status_code == 200
        assert run_res.json()["status"] == "up"
        assert "HTTP 200 OK" in run_res.json()["last_message"]
    finally:
        server.shutdown()


def test_state_machine_retries_and_parent_suppression(monkeypatch):
    alerts_sent: list[dict] = []

    async def fake_dispatch(db, *, incident_id, event_type, title, detail):
        alerts_sent.append({"incident_id": incident_id, "event_type": event_type, "title": title})
        return []

    probe_state = {"parent": "up", "child": "down"}

    async def fake_execute(check_type, config, timeout_seconds, host_ctx):
        if check_type == "ping":
            st = probe_state["parent"]
            return ProbeResult(status=st, latency_ms=2.0 if st == "up" else None, message=f"parent={st}")
        st = probe_state["child"]
        return ProbeResult(status=st, latency_ms=10.0 if st == "up" else None, message=f"child={st}")

    monkeypatch.setattr("app.engine.state_machine.dispatch_alert", fake_dispatch)
    monkeypatch.setattr("app.engine.state_machine.execute_check", fake_execute)

    async def _scenario():
        async with AsyncSessionLocal() as db:
            host = Host(name="SRV-PARENT-TEST", host_type="windows", address="10.0.0.50")
            db.add(host)
            await db.flush()

            parent = ServiceCheck(
                name="Ping SRV-PARENT-TEST",
                check_type="ping",
                host_id=host.id,
                is_host_primary=True,
                failure_threshold=1,
            )
            db.add(parent)
            await db.flush()

            child = ServiceCheck(
                name="Servicio Hijo",
                check_type="windows_service",
                host_id=host.id,
                parent_check_id=parent.id,
                is_host_primary=False,
                failure_threshold=2,
            )
            db.add(child)
            await db.commit()
            await db.refresh(parent)
            await db.refresh(child)

            # Parent is UP, child fails once -> below threshold (2), still not down
            await run_and_record_check(db, parent)
            await run_and_record_check(db, child)
            assert child.status == "unknown"
            assert len(alerts_sent) == 0

            # Parent goes DOWN -> alerts once; child fails 2nd time -> suppressed by parent!
            probe_state["parent"] = "down"
            await run_and_record_check(db, parent)
            assert parent.status == "down"
            assert host.status == "down"
            assert len(alerts_sent) == 1
            assert alerts_sent[0]["event_type"] == "down"

            await run_and_record_check(db, child)
            assert child.status == "down"
            assert len(alerts_sent) == 1  # No extra alert because parent host is down!

            # Both recover -> parent sends recovered alert; suppressed child does not spam
            probe_state["parent"] = "up"
            probe_state["child"] = "up"
            await run_and_record_check(db, parent)
            await run_and_record_check(db, child)
            assert parent.status == "up"
            assert child.status == "up"
            assert [a["event_type"] for a in alerts_sent] == ["down", "recovered"]

    asyncio.run(_scenario())


def test_paused_check_cannot_run_and_primary_host_resets(client: TestClient):
    class OkHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), OkHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        admin_token = _login(client, settings.admin_username, settings.admin_password)
        headers = {"Authorization": f"Bearer {admin_token}"}

        host_res = client.post(
            "/api/hosts",
            headers=headers,
            json={
                "name": "Web-Primary-Pause-Test",
                "host_type": "web",
                "address": f"http://127.0.0.1:{port}",
            },
        )
        assert host_res.status_code == 201
        host_id = host_res.json()["id"]

        chk_res = client.post(
            "/api/checks",
            headers=headers,
            json={
                "name": "Primary Web Pause Test",
                "check_type": "http",
                "host_id": host_id,
                "is_host_primary": True,
                "config": {"url": f"http://127.0.0.1:{port}/", "expected_status": 200},
                "interval_seconds": 30,
                "failure_threshold": 1,
            },
        )
        assert chk_res.status_code == 201
        chk_id = chk_res.json()["id"]

        hosts = {h["id"]: h for h in client.get("/api/hosts", headers=headers).json()}
        assert hosts[host_id]["status"] == "unknown"

        run_res = client.post(f"/api/checks/{chk_id}/run", headers=headers)
        assert run_res.status_code == 200
        assert run_res.json()["status"] == "up"
        hosts = {h["id"]: h for h in client.get("/api/hosts", headers=headers).json()}
        assert hosts[host_id]["status"] == "up"

        toggle_res = client.post(f"/api/checks/{chk_id}/toggle", headers=headers)
        assert toggle_res.status_code == 200
        assert toggle_res.json()["status"] == "paused"
        hosts = {h["id"]: h for h in client.get("/api/hosts", headers=headers).json()}
        assert hosts[host_id]["status"] == "unknown"

        run_paused = client.post(f"/api/checks/{chk_id}/run", headers=headers)
        assert run_paused.status_code == 409
    finally:
        server.shutdown()


def test_initial_degraded_result_creates_warning_incident(monkeypatch):
    alerts_sent: list[dict] = []

    async def fake_dispatch(db, *, incident_id, event_type, title, detail):
        alerts_sent.append({"incident_id": incident_id, "event_type": event_type, "title": title})
        return []

    async def fake_execute(check_type, config, timeout_seconds, host_ctx):
        return ProbeResult(status="degraded", latency_ms=5.0, message="Uso alto de disco")

    monkeypatch.setattr("app.engine.state_machine.dispatch_alert", fake_dispatch)
    monkeypatch.setattr("app.engine.state_machine.execute_check", fake_execute)

    async def _scenario():
        async with AsyncSessionLocal() as db:
            host = Host(name="SRV-DEGRADED-TEST", host_type="linux", address="10.0.0.99")
            db.add(host)
            await db.flush()
            check = ServiceCheck(
                name="Disco SRV-DEGRADED-TEST",
                check_type="linux_system",
                host_id=host.id,
                is_host_primary=False,
                failure_threshold=1,
            )
            db.add(check)
            await db.commit()
            await db.refresh(check)

            await run_and_record_check(db, check)
            assert check.status == "degraded"
            incidents = list(
                (await db.execute(select(Incident).where(Incident.check_id == check.id))).scalars().all()
            )
            assert len(incidents) == 1
            assert incidents[0].severity == "warning"
            assert incidents[0].status == "open"
            assert [a["event_type"] for a in alerts_sent] == ["degraded"]

            # A second degraded result must not duplicate incident or alert
            await run_and_record_check(db, check)
            incidents = list(
                (await db.execute(select(Incident).where(Incident.check_id == check.id))).scalars().all()
            )
            assert len(incidents) == 1
            assert [a["event_type"] for a in alerts_sent] == ["degraded"]

    asyncio.run(_scenario())
