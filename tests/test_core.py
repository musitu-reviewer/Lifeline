import os, uuid, json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np
import pytest
from musitu_infra.persistence import initialize, Store, SemanticMemory, ConflictError
from musitu_infra.gateway import Gateway
from musitu_infra.orchestration import initialize_checkpoints, reasoning_graph, thread_config
from musitu_infra.quant import minimum_variance, solve_linear
from musitu_infra.events import TenantEvents
from tests.auth_helpers import make_test_principal

def fixture_embed(s):
    v=np.zeros(384,dtype=np.float32)
    v[0 if "cat" in s else 1]=1
    return v

@pytest.fixture
def gateway():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert data["messages"]
            body=json.dumps({"id":"fixture","object":"chat.completion","created":1,"model":"fixture",
                "choices":[{"index":0,"message":{"role":"assistant","content":"local HTTP fixture answer"},"finish_reason":"stop"}],
                "usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":15}}).encode()
            self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        gateway=Gateway({"test":{"model":"openai/fixture","api_key":"fixture-not-a-secret","api_base":f"http://127.0.0.1:{server.server_port}/v1","data_classes":["confidential"]}},require_quality_qualification=False)
        gateway.qualify("test",[
            {"messages":[{"role":"user","content":"canary one"}],"expected":"local HTTP fixture answer"},
            {"messages":[{"role":"user","content":"canary two"}],"expected":"local HTTP fixture answer"},
        ], principal=make_test_principal("gateway-operator"), classification="confidential")
        yield gateway
    finally:
        server.shutdown();server.server_close();thread.join()

def test_distributed_persistence(dsn):
    t=uuid.uuid4().hex
    principal=make_test_principal(t)
    a,b=Store(dsn,principal),Store(dsn,principal)
    assert a.put("key",{"a":1},0)==1
    assert b.get("key")==({"a":1},1)
    assert b.put("key",2,1)==2
    with pytest.raises(ConflictError): a.put("key",3,1)
    assert a.get("key")== (2,2)
    assert Store(dsn,make_test_principal(t+"other")).get("key") is None
    assert a.delete("key") and b.get("key") is None

def test_vector_and_lexical(dsn):
    t=uuid.uuid4().hex
    principal=make_test_principal(t)
    m=SemanticMemory(dsn,principal,fixture_embed,"test-v1")
    m.add("a","cat companion");m.add("b","car engine")
    SemanticMemory(dsn,make_test_principal(t+"other"),fixture_embed,"test-v1").add("private","cat")
    assert [r["id"] for r in m.search("cat")]==["a","b"]
    assert m.lexical("companion")==[("a","cat companion")]
    assert SemanticMemory(dsn,principal,fixture_embed,"different-model").search("cat")==[]

def test_litellm_http(gateway):
    principal=make_test_principal("gateway-caller")
    assert gateway.complete("test",[{"role":"user","content":"test"}],principal=principal,classification="confidential")=="local HTTP fixture answer"
    with pytest.raises(ValueError):gateway.complete("unknown",[],principal=principal,classification="confidential")

def test_graph_checkpoint(dsn,gateway):
    t=uuid.uuid4().hex
    principal=make_test_principal(t)
    memory=SemanticMemory(dsn,principal,fixture_embed,"test-v1");memory.add("a","cat fact")
    config=thread_config(principal,"session")
    with reasoning_graph(dsn,memory,gateway,"test") as graph:
        result=graph.invoke({"question":"cat"},config)
        assert result["answer"]=="local HTTP fixture answer" and result["evidence"][0]["id"]=="a"
    with reasoning_graph(dsn,memory,gateway,"test") as graph:
        assert graph.get_state(config).values["answer"]==result["answer"]
        other=make_test_principal(t+"other")
        assert not graph.get_state(thread_config(other,"session")).values

@pytest.mark.asyncio
async def test_jetstream():
    principal=make_test_principal(uuid.uuid4().hex)
    url=os.environ["MUSITU_NATS_URL"]
    async with TenantEvents(url,principal) as events:
        assert await events.publish("event1",{"value":42})==1
        assert await events.publish("event1",{"value":42})==1
    async with TenantEvents(url,principal) as events:
        sub=await events.consumer("worker")
        msgs=await sub.fetch(1,timeout=5)
        assert json.loads(msgs[0].data)=={"event_id":"event1","payload":{"value":42}}
        await msgs[0].ack_sync()

def test_quantitative():
    assert np.allclose(minimum_variance([[1,0],[0,4]]),[.8,.2],atol=1e-6)
    assert np.allclose(solve_linear([[2,0],[0,3]],[4,9]),[2,3])
    with pytest.raises(ValueError):minimum_variance([[1,2],[2,1]])
    with pytest.raises(np.linalg.LinAlgError):solve_linear([[1,1],[1,1]],[1,2])
