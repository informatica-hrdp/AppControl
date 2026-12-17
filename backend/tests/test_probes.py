import asyncio
import json

import pytest

from app.probes import linux_probe, windows_probe
from app.probes.base import HostContext


def _linux_host(**overrides) -> HostContext:
    data = dict(
        id=101,
        name="linux-test",
        host_type="linux",
        address="10.0.0.10",
        port=22,
        username="monitor",
        auth_type="password",
        secret="secret",
    )
    data.update(overrides)
    return HostContext(**data)


def _windows_host(**overrides) -> HostContext:
    data = dict(
        id=102,
        name="win-test",
        host_type="windows",
        address="10.0.0.20",
        port=None,
        username="DOMINIO\\svc_monitor",
        auth_type="password",
        secret="secret",
        winrm_transport="ntlm",
    )
    data.update(overrides)
    return HostContext(**data)


class _FakeWinRMResult:
    def __init__(self, status_code: int = 0, std_out: str = "", std_err: str = ""):
        self.status_code = status_code
        self.std_out = std_out.encode("utf-8")
        self.std_err = std_err.encode("utf-8")


# --- Windows / WinRM probes ---


def test_windows_connection_uses_expected_endpoint_and_transport(monkeypatch):
    captured: dict = {}

    class FakeSession:
        def __init__(self, endpoint, **kwargs):
            captured["endpoint"] = endpoint
            captured.update(kwargs)

        def run_ps(self, script):
            captured["script"] = script
            return _FakeWinRMResult(std_out="PC01 / Windows Server 2022")

    monkeypatch.setattr(windows_probe.winrm, "Session", FakeSession)
    res = asyncio.run(windows_probe.test_windows_connection(_windows_host(), 5))

    assert res.status == "up"
    assert "WinRM OK" in res.message
    assert captured["endpoint"] == "http://10.0.0.20:5985/wsman"
    assert captured["transport"] == "ntlm"
    assert captured["server_cert_validation"] == "ignore"
    assert captured["auth"] == ("DOMINIO\\svc_monitor", "secret")


def test_windows_connection_https_with_cert_validation(monkeypatch):
    captured: dict = {}

    class FakeSession:
        def __init__(self, endpoint, **kwargs):
            captured["endpoint"] = endpoint
            captured.update(kwargs)

        def run_ps(self, script):
            return _FakeWinRMResult(std_out="PC01 / Windows Server 2022")

    monkeypatch.setattr(windows_probe.winrm, "Session", FakeSession)
    host = _windows_host(winrm_use_ssl=True, verify_ssl=True, port=5986)
    res = asyncio.run(windows_probe.test_windows_connection(host, 5))

    assert res.status == "up"
    assert captured["endpoint"] == "https://10.0.0.20:5986/wsman"
    assert captured["server_cert_validation"] == "validate"


def test_windows_connection_handles_transport_errors(monkeypatch):
    class FailingSession:
        def __init__(self, endpoint, **kwargs):
            raise RuntimeError("connection refused")

    monkeypatch.setattr(windows_probe.winrm, "Session", FailingSession)
    res = asyncio.run(windows_probe.test_windows_connection(_windows_host(), 5))
    assert res.status == "down"
    assert "No se pudo conectar por WinRM" in res.message


def test_windows_connection_requires_credentials():
    host = _windows_host(secret=None)
    res = asyncio.run(windows_probe.test_windows_connection(host, 5))
    assert res.status == "down"
    assert "usuario" in res.message.lower()


def test_windows_service_probe_running_stopped_and_invalid(monkeypatch):
    payload = {"name": "Spooler", "status": "Running", "display": "Print Spooler"}
    monkeypatch.setattr(
        windows_probe,
        "_winrm_exec_ps_sync",
        lambda host, script, timeout: (0, json.dumps(payload), ""),
    )
    res = asyncio.run(
        windows_probe.run_windows_service_probe({"service_name": "Spooler"}, 5, _windows_host())
    )
    assert res.status == "up"
    assert res.metrics == {"state": "Running"}

    payload["status"] = "Stopped"
    res = asyncio.run(
        windows_probe.run_windows_service_probe({"service_name": "Spooler"}, 5, _windows_host())
    )
    assert res.status == "down"
    assert "detenido" in res.message.lower()

    called = {"count": 0}

    def fail_if_called(*args, **kwargs):
        called["count"] += 1
        return 0, "{}", ""

    monkeypatch.setattr(windows_probe, "_winrm_exec_ps_sync", fail_if_called)
    res = asyncio.run(
        windows_probe.run_windows_service_probe({"service_name": "Spooler; calc"}, 5, _windows_host())
    )
    assert res.status == "down"
    assert called["count"] == 0
    assert "inv" in res.message.lower()

    res = asyncio.run(windows_probe.run_windows_service_probe({"service_name": "Spooler"}, 5, None))
    assert res.status == "down"


def test_windows_system_probe_metrics_and_thresholds(monkeypatch):
    metrics = {"cpu_pct": 12.5, "ram_pct": 40.0, "disk_pct": 55.5}
    monkeypatch.setattr(
        windows_probe,
        "_winrm_exec_ps_sync",
        lambda host, script, timeout: (0, json.dumps(metrics), ""),
    )

    res = asyncio.run(windows_probe.run_windows_system_probe({}, 5, _windows_host()))
    assert res.status == "up"
    assert res.metrics == metrics

    res = asyncio.run(
        windows_probe.run_windows_system_probe({"max_disk_pct": 50, "drive": "d:"}, 5, _windows_host())
    )
    assert res.status == "degraded"
    assert "Disco D:" in res.message

    res = asyncio.run(windows_probe.run_windows_system_probe({}, 5, None))
    assert res.status == "down"


def test_discover_windows_services_parses_list_and_single_object(monkeypatch):
    rows = [
        {"Name": "Spooler", "DisplayName": "Print Spooler", "State": "Running"},
        {"Name": "wuauserv", "DisplayName": "Windows Update", "State": "Stopped"},
    ]
    monkeypatch.setattr(
        windows_probe,
        "_winrm_exec_ps_sync",
        lambda host, script, timeout: (0, json.dumps(rows), ""),
    )
    items = asyncio.run(windows_probe.discover_windows_services(_windows_host()))
    assert [i["name"] for i in items] == ["Spooler", "wuauserv"]
    assert all(i["suggested_check_type"] == "windows_service" for i in items)

    monkeypatch.setattr(
        windows_probe,
        "_winrm_exec_ps_sync",
        lambda host, script, timeout: (0, json.dumps(rows[0]), ""),
    )
    items = asyncio.run(windows_probe.discover_windows_services(_windows_host()))
    assert len(items) == 1
    assert items[0]["name"] == "Spooler"


# --- Linux / SSH probes ---


def test_ssh_exec_sync_connect_arguments_auth_and_cleanup(monkeypatch):
    captured: dict = {}

    class FakeChannel:
        def recv_exit_status(self):
            return 0

    class FakeStream:
        def __init__(self, data: bytes):
            self.data = data
            self.channel = FakeChannel()

        def read(self):
            return self.data

    class FakeClient:
        def set_missing_host_key_policy(self, policy):
            captured["policy"] = policy

        def connect(self, **kwargs):
            captured["connect"] = kwargs

        def exec_command(self, cmd, timeout=None):
            captured["cmd"] = cmd
            captured["timeout"] = timeout
            return None, FakeStream(b"srv-linux\n"), FakeStream(b"")

        def close(self):
            captured["closed"] = True

    monkeypatch.setattr(linux_probe.paramiko, "SSHClient", FakeClient)

    code, out, err = linux_probe.ssh_exec_sync(_linux_host(), "hostname", 5)
    assert (code, out, err) == (0, "srv-linux", "")
    assert captured["connect"]["hostname"] == "10.0.0.10"
    assert captured["connect"]["port"] == 22
    assert captured["connect"]["username"] == "monitor"
    assert captured["connect"]["password"] == "secret"
    assert captured["cmd"] == "hostname"
    assert captured["closed"] is True


def test_ssh_exec_sync_requires_user_and_key():
    host = _linux_host(username=None)
    with pytest.raises(ValueError):
        linux_probe.ssh_exec_sync(host, "hostname", 5)

    host = _linux_host(auth_type="ssh_key", secret=None)
    with pytest.raises(ValueError):
        linux_probe.ssh_exec_sync(host, "hostname", 5)


def test_linux_connection_ok_and_failure(monkeypatch):
    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (0, "srv-linux\nLinux 6.8", ""),
    )
    res = asyncio.run(linux_probe.test_linux_connection(_linux_host(), 5))
    assert res.status == "up"
    assert "SSH OK" in res.message

    def boom(host, cmd, timeout):
        raise RuntimeError("auth failed")

    monkeypatch.setattr(linux_probe, "ssh_exec_sync", boom)
    res = asyncio.run(linux_probe.test_linux_connection(_linux_host(), 5))
    assert res.status == "down"
    assert "No se pudo conectar por SSH" in res.message


def test_linux_service_probe_active_inactive_and_invalid(monkeypatch):
    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (0, "active\n", ""),
    )
    res = asyncio.run(
        linux_probe.run_linux_service_probe({"service_name": "sshd.service"}, 5, _linux_host())
    )
    assert res.status == "up"
    assert res.metrics == {"state": "active"}

    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (3, "inactive\n", ""),
    )
    res = asyncio.run(
        linux_probe.run_linux_service_probe({"service_name": "cron.service"}, 5, _linux_host())
    )
    assert res.status == "down"
    assert res.metrics == {"state": "inactive"}

    called = {"count": 0}

    def fail_if_called(host, cmd, timeout):
        called["count"] += 1
        return 0, "active", ""

    monkeypatch.setattr(linux_probe, "ssh_exec_sync", fail_if_called)
    res = asyncio.run(
        linux_probe.run_linux_service_probe({"service_name": "sshd; rm -rf /"}, 5, _linux_host())
    )
    assert res.status == "down"
    assert called["count"] == 0

    res = asyncio.run(linux_probe.run_linux_service_probe({"service_name": "sshd"}, 5, None))
    assert res.status == "down"


def test_linux_system_probe_metrics_thresholds_and_errors(monkeypatch):
    metrics = {"cpu_pct": 10.0, "ram_pct": 20.0, "disk_pct": 30.0}
    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (0, json.dumps(metrics), ""),
    )
    res = asyncio.run(linux_probe.run_linux_system_probe({}, 5, _linux_host()))
    assert res.status == "up"
    assert res.metrics == metrics

    res = asyncio.run(
        linux_probe.run_linux_system_probe({"max_ram_pct": 15}, 5, _linux_host())
    )
    assert res.status == "degraded"
    assert "RAM 20.0%" in res.message

    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (0, "not-json", ""),
    )
    res = asyncio.run(linux_probe.run_linux_system_probe({}, 5, _linux_host()))
    assert res.status == "down"

    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (1, "", "permission denied"),
    )
    res = asyncio.run(linux_probe.run_linux_system_probe({}, 5, _linux_host()))
    assert res.status == "down"

    res = asyncio.run(linux_probe.run_linux_system_probe({}, 5, None))
    assert res.status == "down"


def test_discover_linux_services_parsing_and_errors(monkeypatch):
    output = (
        "ssh.service loaded active running OpenBSD Secure Shell server\n"
        "cron.service loaded inactive dead Regular background program processing daemon\n"
    )
    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (0, output, ""),
    )
    items = asyncio.run(linux_probe.discover_linux_services(_linux_host()))
    assert [i["name"] for i in items] == ["ssh.service", "cron.service"]
    assert [i["state"] for i in items] == ["active", "inactive"]
    assert all(i["suggested_check_type"] == "linux_service" for i in items)

    monkeypatch.setattr(
        linux_probe,
        "ssh_exec_sync",
        lambda host, cmd, timeout: (1, "", "systemctl: not found"),
    )
    with pytest.raises(RuntimeError):
        asyncio.run(linux_probe.discover_linux_services(_linux_host()))
