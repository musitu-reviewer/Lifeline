from collections.abc import Callable
from typing import Any
import numpy as np
import psycopg
from psycopg.types.json import Jsonb
from pgvector.psycopg import register_vector

DIM = 384

def initialize(dsn: str) -> None:
    """Run once with an authorized migration identity."""
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute("""CREATE TABLE IF NOT EXISTS musitu_kv (
            tenant text NOT NULL, key text NOT NULL, value jsonb NOT NULL,
            version bigint NOT NULL DEFAULT 1, PRIMARY KEY (tenant,key))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS musitu_memory (
            tenant text NOT NULL, id text NOT NULL, body text NOT NULL,
            embedding vector(384) NOT NULL, model text NOT NULL,
            PRIMARY KEY (tenant,id))""")
        conn.execute("""CREATE INDEX IF NOT EXISTS musitu_memory_lex
            ON musitu_memory USING gin (to_tsvector('simple',body))""")
        conn.execute("""CREATE INDEX IF NOT EXISTS musitu_memory_cosine
            ON musitu_memory USING hnsw (embedding vector_cosine_ops)""")

class ConflictError(RuntimeError): pass

class Store:
    def __init__(self, dsn: str, tenant: str):
        if not tenant: raise ValueError("tenant required")
        self.dsn, self.tenant = dsn, tenant
    def _connect(self):
        return psycopg.connect(self.dsn, connect_timeout=5, options="-c statement_timeout=10000 -c lock_timeout=3000")
    def put(self, key: str, value: Any, expected_version: int | None = None) -> int:
        with self._connect() as c:
            if expected_version is None:
                row = c.execute("""INSERT INTO musitu_kv(tenant,key,value) VALUES (%s,%s,%s)
                    ON CONFLICT (tenant,key) DO UPDATE SET value=EXCLUDED.value,version=musitu_kv.version+1
                    RETURNING version""",(self.tenant,key,Jsonb(value))).fetchone()
            elif expected_version == 0:
                row = c.execute("""INSERT INTO musitu_kv(tenant,key,value) VALUES (%s,%s,%s)
                    ON CONFLICT DO NOTHING RETURNING version""",(self.tenant,key,Jsonb(value))).fetchone()
            else:
                row = c.execute("""UPDATE musitu_kv SET value=%s, version=version+1
                    WHERE tenant=%s AND key=%s AND version=%s RETURNING version""",
                    (Jsonb(value),self.tenant,key,expected_version)).fetchone()
            if row is None: raise ConflictError("version conflict")
            return row[0]
    def get(self, key: str):
        with self._connect() as c:
            return c.execute("SELECT value,version FROM musitu_kv WHERE tenant=%s AND key=%s",(self.tenant,key)).fetchone()
    def delete(self, key: str) -> bool:
        with self._connect() as c:
            return c.execute("DELETE FROM musitu_kv WHERE tenant=%s AND key=%s",(self.tenant,key)).rowcount == 1

class SemanticMemory(Store):
    def __init__(self, dsn: str, tenant: str, embed: Callable[[str], Any], model_id: str):
        super().__init__(dsn,tenant)
        if not model_id: raise ValueError("embedding model identity required")
        self.embed, self.model_id = embed,model_id
    def _vector(self, text: str):
        v = np.asarray(self.embed(text),dtype=np.float32)
        if v.shape != (DIM,) or not np.isfinite(v).all() or np.linalg.norm(v) == 0:
            raise ValueError("invalid embedding")
        return v
    def add(self, item_id: str, body: str):
        if not body.strip() or len(body)>100000: raise ValueError("invalid memory text")
        v = self._vector(body)
        with self._connect() as c:
            register_vector(c)
            c.execute("""INSERT INTO musitu_memory(tenant,id,body,embedding,model) VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT (tenant,id) DO UPDATE SET body=EXCLUDED.body,embedding=EXCLUDED.embedding,model=EXCLUDED.model""",
                (self.tenant,item_id,body,v,self.model_id))
    def search(self, query: str, limit: int=5):
        if not query.strip() or not 1 <= limit <= 100: raise ValueError("invalid search")
        v = self._vector(query)
        with self._connect() as c:
            register_vector(c)
            rows = c.execute("""SELECT id,body,1-(embedding <=> %s) AS similarity
                FROM musitu_memory WHERE tenant=%s AND model=%s
                ORDER BY embedding <=> %s,id LIMIT %s""",(v,self.tenant,self.model_id,v,limit)).fetchall()
        return [{"id":i,"body":b,"similarity":float(s)} for i,b,s in rows]
    def lexical(self, query: str, limit: int=5):
        if not query.strip() or not 1<=limit<=100: raise ValueError("invalid search")
        with self._connect() as c:
            return c.execute("""SELECT id,body FROM musitu_memory WHERE tenant=%s
              AND to_tsvector('simple',body) @@ plainto_tsquery('simple',%s)
              ORDER BY id LIMIT %s""",(self.tenant,query,limit)).fetchall()
