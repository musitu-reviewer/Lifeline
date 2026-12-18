"""PostgreSQL transactional outbox; delivery is at least once, not exactly once."""
import hashlib, json
import psycopg

class Outbox:
    def __init__(self, dsn, tenant):
        self.dsn,self.tenant=dsn,tenant
    async def drain(self, events, limit=100):
        if not 1<=limit<=1000: raise ValueError("invalid batch limit")
        count=0
        async with await psycopg.AsyncConnection.connect(self.dsn,connect_timeout=5,
                options="-c statement_timeout=10000 -c lock_timeout=3000") as conn:
            for _ in range(limit):
                async with conn.transaction():
                    cur=await conn.execute("""SELECT event_id,payload FROM musitu_outbox
                        WHERE tenant=%s AND sent_at IS NULL ORDER BY created_at,event_id
                        FOR UPDATE SKIP LOCKED LIMIT 1""",(self.tenant,))
                    row=await cur.fetchone()
                    if row is None: break
                    event_id,payload=row
                    # Stable across delivery retries, namespaced across tenants.
                    wire_id=hashlib.sha256(json.dumps([self.tenant,event_id],separators=(",",":")).encode()).hexdigest()
                    await events.publish(wire_id,payload)
                    await conn.execute("""UPDATE musitu_outbox SET sent_at=now()
                        WHERE tenant=%s AND event_id=%s""",(self.tenant,event_id))
                    count+=1
        return count
