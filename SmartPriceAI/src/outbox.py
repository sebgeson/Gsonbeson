"""Durable single-writer outbox. Remote append is not an atomic transaction."""
import json
import time
from src.pipeline import key
from src.sheets import HEADERS

class Outbox:
    def __init__(self, db, destination, clock=time.time):
        if not destination:
            raise ValueError("Destination required")
        self.db,self.destination,self.clock=db,destination,clock
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS export_queue (
                destination TEXT NOT NULL, identity TEXT NOT NULL,
                payload TEXT NOT NULL, done INTEGER DEFAULT 0,
                attempts INTEGER DEFAULT 0, retry_at REAL DEFAULT 0,
                PRIMARY KEY(destination,identity))""")
    def enqueue(self, values):
        if len(values)!=len(HEADERS):
            raise ValueError("Invalid row width")
        identity=json.dumps(key(values))
        self.db.execute("INSERT OR IGNORE INTO export_queue(destination,identity,payload) VALUES (?,?,?)",
                        (self.destination,identity,json.dumps(values,allow_nan=False)))
    def drain(self, read_rows, append_raw, limit=100):
        if not 1<=limit<=1000:
            raise ValueError("Invalid batch size")
        # Serialize workers sharing this database. Never share a connection across workers.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            batch=self.db.execute("""SELECT identity,payload,attempts FROM export_queue
                WHERE destination=? AND done=0 AND retry_at<=? ORDER BY rowid LIMIT ?""",
                (self.destination,self.clock(),limit)).fetchall()
            if not batch:
                self.db.commit()
                return 0
            def snapshot():
                rows=read_rows()
                if not rows or tuple(rows[0])!=HEADERS:
                    raise ValueError("Unexpected destination schema")
                return {json.dumps(key(r)) for r in rows[1:]}
            try:
                seen=snapshot()
                pending=[json.loads(p) for i,p,a in batch if i not in seen]
                if pending:
                    append_raw(pending)
                seen=snapshot()
                if any(i not in seen for i,p,a in batch):
                    raise RuntimeError("Export readback mismatch")
            except Exception:
                for i,p,a in batch:
                    self.db.execute("""UPDATE export_queue SET attempts=?,retry_at=?
                        WHERE destination=? AND identity=?""",
                        (a+1,self.clock()+min(3600,2**min(a+1,12)),self.destination,i))
                self.db.commit()
                raise
            self.db.executemany("UPDATE export_queue SET done=1 WHERE destination=? AND identity=?",
                                [(self.destination,i) for i,p,a in batch])
            self.db.commit()
            return len(pending)
        except BaseException:
            self.db.rollback()
            raise
