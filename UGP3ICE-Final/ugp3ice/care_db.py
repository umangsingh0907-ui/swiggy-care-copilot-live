import os, csv, hashlib, json
from contextvars import ContextVar
from contextlib import contextmanager
import psycopg
from psycopg.types.json import Jsonb

url = os.getenv("DATABASE_URL")
current = ContextVar("connection",default=None)

def connect():
    return psycopg.connect(url,connect_timeout=12)

def initialize():
    if not url: return
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(283910)")
        db.execute("CREATE TABLE IF NOT EXISTS care_orders(order_id text PRIMARY KEY,customer_id text NOT NULL,city text NOT NULL,details jsonb NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS care_chats(session_hash text PRIMARY KEY,history jsonb NOT NULL,updated_at timestamptz NOT NULL DEFAULT now())")
        if db.execute("SELECT count(*) FROM care_orders").fetchone()[0] == 0:
            with open("data/processed/orders_clean.csv",encoding="utf8") as f, db.cursor().copy("COPY care_orders FROM STDIN") as cp:
                for row in csv.DictReader(f):
                    for key in list(row)[3:]:
                        if key not in ('city','city_tier','cuisine_category','membership_level','payment_mode','weather'):
                            row[key]=json.loads(row[key].lower())
                    cp.write_row((row['order_id'],row['customer_id'],row['city'],json.dumps(row)))
        if db.execute("SELECT count(*) FROM care_orders").fetchone()[0]!=4000:
            raise RuntimeError("Expected 4000 sample orders")

def lookup(oid):
    row=current.get().execute("SELECT details FROM care_orders WHERE order_id=%s",(oid,)).fetchone()
    return [] if not row else [row[0]]

@contextmanager
def conversation(token):
    key=hashlib.sha256(token.encode()).hexdigest()
    with connect() as db:
        db.execute("DELETE FROM care_chats WHERE updated_at < now()-interval '24 hours'")
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",(key,))
        row=db.execute("SELECT history FROM care_chats WHERE session_hash=%s",(key,)).fetchone()
        history=row[0] if row else []
        marker=current.set(db)
        try:
            yield history
            if history:
                db.execute("""INSERT INTO care_chats(session_hash,history) VALUES (%s,%s)
                ON CONFLICT(session_hash) DO UPDATE SET history=excluded.history,updated_at=now()""",(key,Jsonb(history[-12:])))
            else:
                db.execute("DELETE FROM care_chats WHERE session_hash=%s",(key,))
        finally:
            current.reset(marker)
