import json, re, hashlib
import nats
from nats.js.api import StreamConfig, StorageType
from nats.js.errors import NotFoundError

from .security import Principal

class Events:
    def __init__(self, url: str, namespace="musitu"):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,60}",namespace):
            raise ValueError("invalid namespace")
        self.url,self.namespace=url,namespace
        self.stream=namespace.upper()+"_EVENTS"
        self.subject=namespace+".events"
    async def __aenter__(self):
        self.nc=await nats.connect(self.url,connect_timeout=3,max_reconnect_attempts=2)
        self.js=self.nc.jetstream(timeout=5)
        try:
            try:
                await self.js.stream_info(self.stream)
            except NotFoundError:
                await self.js.add_stream(config=StreamConfig(name=self.stream,subjects=[self.subject],
                    storage=StorageType.FILE,max_bytes=100_000_000,max_age=86400))
        except Exception:
            await self.nc.close()
            raise
        return self
    async def __aexit__(self,*args):
        await self.nc.close()
    async def publish(self,event_id: str, payload: dict):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",event_id): raise ValueError("invalid event id")
        body=json.dumps({"event_id":event_id,"payload":payload},allow_nan=False).encode()
        if len(body)>65536: raise ValueError("event too large")
        ack=await self.js.publish(self.subject,body,headers={"Nats-Msg-Id":event_id},timeout=5)
        return ack.seq
    async def consumer(self,durable: str):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",durable): raise ValueError("invalid durable")
        return await self.js.pull_subscribe(self.subject,durable=durable,stream=self.stream)


class TenantEvents(Events):
    """Tenant-derived namespace and scoped event operations for application use."""
    def __init__(self, url: str, principal: Principal):
        if not isinstance(principal, Principal):
            raise TypeError("verified Principal required")
        super().__init__(url, "tenant_" + hashlib.sha256(principal.tenant_id.encode()).hexdigest()[:20])
        self._principal = principal

    async def publish(self, event_id: str, payload: dict):
        self._principal.require("events:write")
        return await super().publish(event_id, payload)

    async def consumer(self, durable: str):
        self.principal.require("events:read")
        return await super().consumer(durable)
