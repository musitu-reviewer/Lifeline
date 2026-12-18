"""Trusted-service facade. Authenticate and authorize tenant identity before construction."""
import hashlib, uuid
from musitu_infra.persistence import Store, SemanticMemory
from musitu_infra.orchestration import reasoning_graph,thread_config
from musitu_infra.events import Events
from musitu_infra.outbox import Outbox
from musitu_infra.documents import Documents
from musitu_infra.tools import ToolRunner
from musitu_infra.quant import solve_linear,minimum_variance

class Runtime:
    def __init__(self, *, dsn, nats_url, tenant, embed, model_id, gateway, model_alias, document_root, tools=None):
        self.dsn,self.tenant,self.nats_url=dsn,tenant,nats_url
        self.memory=SemanticMemory(dsn,tenant,embed,model_id)
        self.store=Store(dsn,tenant)
        self.outbox=Outbox(dsn,tenant)
        self.event_namespace="musitu_"+hashlib.sha256(tenant.encode()).hexdigest()[:20]
        self.gateway,self.model_alias=gateway,model_alias
        self.documents=Documents(document_root)
        self.tools=tools or ToolRunner()
    def _event(self,kind,entity):
        return (uuid.uuid4().hex,{"kind":kind,"entity":entity})
    def ingest(self,document_id,relative_path):
        converted=self.documents.convert(relative_path)
        markdown=converted["markdown"]
        self.memory.add(document_id,markdown,event=self._event("document.indexed",document_id))
        return {"id":document_id,"characters":len(markdown)}
    def answer(self,session,question):
        if not question.strip() or len(question)>10000: raise ValueError("invalid question")
        with reasoning_graph(self.dsn,self.memory,self.gateway,self.model_alias) as graph:
            result=graph.invoke({"question":question},thread_config(self.tenant,session))
        record={"answer":result["answer"],"evidence_ids":[item["id"] for item in result["evidence"]]}
        self.store.put("answer:"+session,record,event=self._event("answer.completed",session))
        return record
    def calculate(self,operation,payload):
        # No broker calls, trading actions, dynamic code or external network.
        if operation=="solve_linear":
            if not 1<=len(payload["a"])<=200: raise ValueError("matrix size out of bounds")
            result=solve_linear(payload["a"],payload["b"]).tolist()
        elif operation=="minimum_variance":
            result=minimum_variance(payload["covariance"]).tolist()
        else: raise ValueError("unknown quantitative operation")
        key=uuid.uuid4().hex
        self.store.put("calculation:"+key,result,event=self._event("calculation.completed",key))
        return result
    def run_tool(self,operation,payload,timeout=5,cancel=None):
        result=self.tools.run(operation,payload,timeout=timeout,cancel=cancel)
        key=uuid.uuid4().hex
        self.store.put("tool:"+key,result,event=self._event("tool.completed",key))
        return result
    async def flush_events(self,limit=100):
        async with Events(self.nats_url,self.event_namespace) as events:
            return await self.outbox.drain(events,limit)
