import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit
import uuid

import psycopg
import pytest

from musitu_infra.persistence import Store, ConflictError
from musitu_infra.events import Events
from tests.auth_helpers import make_test_principal


def test_concurrent_compare_and_swap_is_serializable(dsn):
    principal = make_test_principal(uuid.uuid4().hex)
    store = Store(dsn, principal)
    store.put("contended", {"winner": 0}, expected_version=0)

    def writer(value):
        try:
            return store.put("contended", {"winner": value}, expected_version=1)
        except ConflictError:
            return None

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(writer, range(16)))
    assert sum(result == 2 for result in results) == 1
    assert sum(result is None for result in results) == 15
    value, version = store.get("contended")
    assert version == 2 and value["winner"] in range(16)


def test_database_connection_failure_does_not_poison_next_request(dsn):
    principal = make_test_principal(uuid.uuid4().hex)
    Store(dsn, principal).put("recovery", {"state": "persisted"}, expected_version=0)
    parts = urlsplit(dsn)
    broken = urlunsplit((parts.scheme, f"{parts.hostname}:1", parts.path, parts.query, parts.fragment))
    with pytest.raises(psycopg.OperationalError):
        Store(broken, principal).get("recovery")
    assert Store(dsn, principal).get("recovery")[0] == {"state": "persisted"}


@pytest.mark.asyncio
async def test_nats_connection_failure_then_recovery():
    namespace = "musitu_" + uuid.uuid4().hex[:12]
    with pytest.raises(Exception):
        async with Events("nats://127.0.0.1:1", namespace):
            pass
    async with Events("nats://127.0.0.1:4222", namespace) as bus:
        assert await bus.publish("recovery-event", {"ok": True}) == 1
        consumer = await bus.consumer("recovery")
        msg = (await consumer.fetch(1, timeout=5))[0]
        assert json.loads(msg.data)["payload"] == {"ok": True}
        await msg.ack_sync()
