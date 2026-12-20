import os,uuid
from pathlib import Path
import pytest
from musitu_infra.embeddings import SentenceEncoder
from musitu_infra.persistence import initialize,SemanticMemory
from musitu_infra.documents import Documents
from tests.auth_helpers import make_test_principal

def test_real_embedding_retrieval():
    dsn=os.environ["MUSITU_DATABASE_URL"];initialize(os.environ.get("MUSITU_MIGRATION_DATABASE_URL",dsn))
    enc=SentenceEncoder(revision=os.environ.get("MUSITU_EMBEDDING_REVISION"))
    m=SemanticMemory(dsn,make_test_principal(uuid.uuid4().hex),enc,enc.model_id)
    m.add("animal","A kitten is a young domestic cat.")
    m.add("machine","An internal combustion engine powers a vehicle.")
    assert m.search("small pet feline",1)[0]["id"]=="animal"

def test_docling(tmp_path):
    root=tmp_path/"approved";root.mkdir()
    (root/"example.html").write_text("<html><body><h1>MUSITU document</h1><table><tr><th>Item</th><th>Value</th></tr><tr><td>Alpha</td><td>42</td></tr></table></body></html>")
    outside=tmp_path/"private.html";outside.write_text("private")
    doc=Documents(root).convert("example.html")
    assert "MUSITU document" in doc["markdown"] and "Alpha" in doc["markdown"] and "42" in doc["markdown"]
    with pytest.raises(ValueError):Documents(root).convert("../private.html")
