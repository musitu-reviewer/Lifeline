"""Real public CPU-model qualification; not a frontier benchmark."""
import json,os,uuid
from musitu_infra.documents import Documents
from musitu_infra.embeddings import SentenceEncoder
from musitu_infra.persistence import initialize,SemanticMemory,Store
from musitu_infra.gateway import Gateway
from musitu_infra.orchestration import initialize_checkpoints,reasoning_graph,thread_config
from musitu_infra.events import TenantEvents
from tests.auth_helpers import make_test_principal
import pytest

@pytest.mark.asyncio
async def test_document_to_model_to_persistence_to_event(tmp_path):
    dsn=os.environ["MUSITU_DATABASE_URL"]
    migration_dsn=os.environ.get("MUSITU_MIGRATION_DATABASE_URL",dsn)
    initialize(migration_dsn);initialize_checkpoints(migration_dsn)
    principal=make_test_principal(uuid.uuid4().hex)
    doc=tmp_path/"inventory.html"
    doc.write_text("<html><body><h1>Warehouse report</h1><p>The warehouse contains exactly 42 blue boxes.</p></body></html>")
    extracted=Documents(tmp_path).convert("inventory.html")["markdown"]
    assert "42 blue boxes" in extracted
    enc=SentenceEncoder()
    memory=SemanticMemory(dsn,principal,enc,enc.model_id,data_classification="public")
    memory.add("warehouse",extracted)
    memory.add("unrelated","A violin is a musical instrument.")
    assert memory.search("warehouse inventory blue boxes",1)[0]["id"]=="warehouse"
    gateway=Gateway({"local":{"model":"openai/musitu-small","api_key":"local-only","api_base":"http://127.0.0.1:18080/v1","data_classes":["public"]}},timeout=60,max_tokens=128,require_quality_qualification=False)
    gateway.qualify("local",[
        {"messages":[{"role":"user","content":"Reply with exactly the word READY."}],"expected":"READY"},
        {"messages":[{"role":"user","content":"Reply with exactly the number 2."}],"expected":"2"},
    ], principal=principal, classification="public")
    # Require a genuine live response, and correctness on a narrow retrieval contract.
    config=thread_config(principal,"inventory")
    with reasoning_graph(dsn,memory,gateway,"local") as graph:
        result=graph.invoke({"question":"How many blue boxes does the warehouse contain? Answer using the retrieved warehouse report."},config)
        assert "42" in result["answer"],repr(result["answer"])
        assert result["evidence"][0]["id"]=="warehouse"
    with reasoning_graph(dsn,memory,gateway,"local") as graph:
        assert graph.get_state(config).values["answer"]==result["answer"]
    store=Store(dsn,principal)
    store.put("answer",{"answer":result["answer"],"evidence_id":"warehouse"},0)
    assert Store(dsn,principal).get("answer")[0]["evidence_id"]=="warehouse"
    tenant=principal.tenant_id
    async with TenantEvents(os.environ["MUSITU_NATS_URL"],principal) as bus:
        await bus.publish("answer1",{"evidence_id":"warehouse","answer":result["answer"]})
        consumer=await bus.consumer("qualification")
        msg=(await consumer.fetch(1,timeout=5))[0]
        assert json.loads(msg.data)["payload"]["answer"]==result["answer"]
        await msg.ack_sync()
    print("MUSITU_LIVE_DOCUMENT_REASONING_CONTRACT_PASS")
