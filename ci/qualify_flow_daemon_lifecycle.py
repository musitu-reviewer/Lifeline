"""Scoped publisher Flow daemon lifecycle: no site, no agent session, no network."""
import json
import os
from pathlib import Path
import socket
import stat
import time

from frappe.flow.daemon import lifecycle as flow
from frappe.flow.daemon.client import DaemonClient, DaemonError
from frappe.utils import get_bench_path
from qualify_flow_runtime_layout import check_layout, require


def await_stopped():
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if not flow.healthy() and not flow.pid_file().exists():
            return
        time.sleep(0.1)
    raise RuntimeError("Flow shutdown not confirmed")


def read_health():
    require(flow.healthy(), "Publisher daemon health check failed")
    pid = int(flow.pid_file().read_text())
    status = Path(f"/proc/{pid}/status").read_text()
    ids = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
    require(all(int(v) == os.getuid() for v in ids["Uid"].split()), "Daemon UID differs")
    require(all(int(v) == os.getgid() for v in ids["Gid"].split()), "Daemon GID differs")
    require(int(ids["CapEff"].strip(), 16) == 0, "Daemon effective capabilities not empty")
    st = flow.socket_path().lstat()
    require(stat.S_ISSOCK(st.st_mode) and st.st_uid == os.getuid(), "Daemon socket identity differs")
    require(stat.S_IMODE(st.st_mode) & 0o077 == 0, "Daemon socket exposes other identities")
    require(not flow.flow_sites(), "Unexpected provisioned Flow tenant")
    with DaemonClient(str(flow.socket_path())) as client:
        response = client.healthz()
        require(isinstance(response, dict), "Unexpected daemon health response")
        try:
            client.get_session("synthetic-unprovisioned")
        except DaemonError as exc:
            require(exc.status in (400, 401, 403, 404, 422), "Unexpected unauthenticated request result")
            denied_status = exc.status
        else:
            raise AssertionError("Unprovisioned caller received a session")
    return pid, denied_status


def main():
    root = Path(get_bench_path())
    require(root == Path("/work/bench") and os.getuid() != 0 and os.getgid() != 0,
            "Exact isolated nonroot fixture required")
    require({name for _, name in socket.if_nameindex()} == {"lo"}, "External network interface present")
    require(not flow.supervised() and not flow.flow_sites(), "Fixture must have no provisioned tenant")
    check_layout(root, flow.runtime_dir(), flow.state_dir(), os.getuid())
    require(not flow.healthy() and not flow.pid_file().exists(), "Unexpected running daemon")
    marker = flow.state_dir() / "qualification-marker"
    marker.write_text("synthetic lifecycle fixture", encoding="utf-8")
    try:
        flow.start()
        first, denied = read_health()
        require(flow.ensure_running() is False, "Duplicate start not idempotent")
        flow.restart()
        second, denied_after = read_health()
        require(second != first, "Restart did not replace the daemon process")
        require(marker.read_text() == "synthetic lifecycle fixture", "State directory marker lost")
        flow.stop()
        await_stopped()
        flow.start()
        third, denied_again = read_health()
        require(third != second, "Start after stop did not create a new process")
    finally:
        flow.stop()
        await_stopped()
        marker.unlink(missing_ok=True)
    print(json.dumps({
        "classification": "SCOPED_PUBLISHER_FLOW_DAEMON_LIFECYCLE",
        "startup": "PASS", "health": "PASS", "idempotent_start": "PASS",
        "restart": "PASS", "shutdown": "PASS", "start_after_stop": "PASS",
        "nonroot_uid_gid": "PASS", "no_effective_capabilities": True,
        "private_socket": True, "external_network": False,
        "state_directory_marker_preserved": True,
        "unprovisioned_read_denied_statuses": [denied, denied_after, denied_again],
        "tenant_session_persistence": "NOT_RUN", "agent_execution": "NOT_RUN",
        "scheduler": "NOT_RUN", "final_image": "NOT_RUN", "release_authorized": False
    }, sort_keys=True))


if __name__ == "__main__":
    main()
