import os,uuid,json
import psycopg
import pytest
from musitu_infra.persistence import initialize, SemanticMemory
from musitu_infra.orchestration import initialize_checkpoints
from musitu_infra.embeddings import SentenceEncoder
from musitu_infra.gateway import Gateway
from musitu_infra.runtime import Runtime
from musitu_infra.events import Events
from musitu_infra.outbox import Outbox

@pytest.mark.asyncio
async def test_real_integrated_system(tmp_path):
    dsn=os.environ["MUSITU_DATABASE_URL"];url=os.environ["MUSITU_NATS_URL"]
    initialize(dsn);initialize_checkpoints(dsn)
    encoder=SentenceEncoder(revision=os.environ["MUSITU_EMBEDDING_REVISION"])
    gateway=Gateway({"local":{"model":"openai/qwen2.5:0.5b-instruct","api_key":"local-only","api_base":"http://127.0.0.1:11434/v1"}},timeout=90,max_tokens=64)
    tenant=uuid.uuid4().hex
    runtime=Runtime(dsn=dsn,nats_url=url,tenant=tenant,embed=encoder,model_id=encoder.model_id,
        gateway=gateway,model_alias="local",document_root=tmp_path)
    (tmp_path/"calibration.html").write_text("<html><body><h1>Calibration reference</h1><p>The laboratory calibration reference code is MUSITU-731.</p><table><tr><th>Reference</th><th>Code</th></tr><tr><td>Calibration</td><td>MUSITU-731</td></tr></table></body></html>")
    assert runtime.ingest("calibration","calibration.html")["characters"]>0
    runtime.memory.add("irrelevant","A kitten sleeps near a garden.")
    assert runtime.memory.search("laboratory calibration reference code",1)[0]["id"]=="calibration"
    response=runtime.answer("session","What is the laboratory calibration reference code?")
    assert response["answer"].strip() and response["evidence_ids"][0]=="calibration"
    assert runtime.store.get("answer:session")[0]==response
    assert runtime.calculate("solve_linear",{"a":[[2,0],[0,3]],"b":[4,9]})==[2.,3.]
    assert runtime.run_tool("sum",[1,2,3],timeout=15)=={"result":6}
    # Event delivery failure leaves all committed state/events recoverable.
    class UnavailableEvents:
        async def publish(self,*args):raise ConnectionError("synthetic unavailable broker")
    with pytest.raises(ConnectionError):
        await runtime.outbox.drain(UnavailableEvents())
    assert await runtime.flush_events()==4
    assert await runtime.flush_events()==0
    async with Events(url,runtime.event_namespace) as events:
        sub=await events.consumer("qualification")
        received=[]
        while len(received)<4:
            for message in await sub.fetch(4-len(received),timeout=5):
                received.append(json.loads(message.data)["payload"]["kind"])
                await message.ack_sync()
        assert set(received)=={"document.indexed","answer.completed","calculation.completed","tool.completed"}
    # An outbox write failure rolls back the associated memory insert.
    m=runtime.memory
    m.add("first","First event",event=("duplicate",{"kind":"test"}))
    with pytest.raises(psycopg.errors.UniqueViolation):
        m.add("second","Second event",event=("duplicate",{"kind":"test"}))
    assert "second" not in [x["id"] for x in m.search("Second event",100)]
    print("REAL_INTEGRATION_REFERENCE_ANSWER_MATCH", "MUSITU-731" in response["answer"])
