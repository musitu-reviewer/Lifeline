"""Explicit post-restart checks used by the GitHub qualification workflow."""
import argparse
import asyncio
import json
import os
import uuid

from musitu_infra.events import TenantEvents
from musitu_infra.persistence import Store
from tests.auth_helpers import make_test_principal


def database_check():
    principal = make_test_principal(uuid.uuid4().hex)
    store = Store(os.environ["MUSITU_DATABASE_URL"], principal)
    store.put("restart-recovery", {"recovered": True}, expected_version=0)
    assert store.get("restart-recovery")[0]["recovered"] is True


async def nats_check():
    principal = make_test_principal(uuid.uuid4().hex)
    async with TenantEvents(os.environ["MUSITU_NATS_URL"], principal) as bus:
        await bus.publish("restart-recovery", {"recovered": True})
        consumer = await bus.consumer("restart-recovery")
        messages = await consumer.fetch(1, timeout=5)
        assert json.loads(messages[0].data)["payload"]["recovered"] is True
        await messages[0].ack_sync()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("component", choices=["database", "nats"])
    component = parser.parse_args().component
    if component == "database":
        database_check()
    else:
        asyncio.run(nats_check())


if __name__ == "__main__":
    main()
