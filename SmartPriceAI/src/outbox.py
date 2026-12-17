"""Durable single-writer outbox. Remote append is not an atomic transaction."""
from collections import Counter
import json
import time
from src.pipeline import key
from src.sheets import HEADERS

class Outbox:
    def __init__(self, db, destination, clock=time.time, *, headers=HEADERS, identity=key, table='export_queue'):
        if table not in ('export_queue','international_export_queue'):
            raise ValueError('Invalid queue table')
        self.headers,self.identity,self.table=tuple(headers),identity,table
        if not destination:
            raise ValueError("Destination required")
        self.db,self.destination,self.clock=db,destination,clock
        with db:
            db.execute(f"""CREATE TABLE IF NOT EXISTS {self.table} (
                destination TEXT NOT NULL, identity TEXT NOT NULL,
                payload TEXT NOT NULL, done INTEGER DEFAULT 0,
                attempts INTEGER DEFAULT 0, retry_at REAL DEFAULT 0,
                PRIMARY KEY(destination,identity))""")
    def enqueue(self, values):
        if len(values)!=len(self.headers):
            raise ValueError("Invalid row width")
        identity=json.dumps(self.identity(values))
        self.db.execute(f"INSERT OR IGNORE INTO {self.table}(destination,identity,payload) VALUES (?,?,?)",
                        (self.destination,identity,json.dumps(values,allow_nan=False)))
    def drain(self, read_rows, append_raw, limit=100):
        if not 1<=limit<=1000:
            raise ValueError("Invalid batch size")
        # Serialize workers sharing this database. Never share a connection across workers.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            batch=self.db.execute(f"""SELECT identity,payload,attempts FROM {self.table}
                WHERE destination=? AND done=0 AND retry_at<=? ORDER BY rowid LIMIT ?""",
                (self.destination,self.clock(),limit)).fetchall()
            if not batch:
                self.db.commit()
                return 0
            def snapshot():
                rows=read_rows()
                if not rows or tuple(rows[0])!=self.headers:
                    raise ValueError("Unexpected destination schema")
                return Counter(json.dumps(self.identity(r)) for r in rows[1:])
            try:
                seen=snapshot()
                if any(seen[i]>1 for i,p,a in batch):
                    raise RuntimeError("Duplicate observation in destination")
                pending=[json.loads(p) for i,p,a in batch if not seen[i]]
                if pending:
                    append_raw(pending)
                seen=snapshot()
                if any(seen[i]!=1 for i,p,a in batch):
                    raise RuntimeError("Export readback mismatch")
            except Exception:
                for i,p,a in batch:
                    self.db.execute(f"""UPDATE {self.table} SET attempts=?,retry_at=?
                        WHERE destination=? AND identity=?""",
                        (a+1,self.clock()+min(3600,2**min(a+1,12)),self.destination,i))
                self.db.commit()
                raise
            self.db.executemany(f"UPDATE {self.table} SET done=1 WHERE destination=? AND identity=?",
                                [(self.destination,i) for i,p,a in batch])
            self.db.commit()
            return len(pending)
        except BaseException:
            self.db.rollback()
            raise
