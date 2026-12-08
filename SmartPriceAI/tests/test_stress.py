"""Real subprocess termination and concurrent SQLite workers; isolated remote stand-in."""
from contextlib import closing
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from src.outbox import Outbox
from src.sheets import HEADERS

WORKER = """
import sys, sqlite3, json, os
from contextlib import closing
from src.outbox import Outbox
from src.sheets import HEADERS
db=sqlite3.connect(sys.argv[1],timeout=30)
q=Outbox(db,'test')
remote=sys.argv[2]
def read():
    with closing(sqlite3.connect(remote)) as r, r:
        return [list(HEADERS)]+[json.loads(x[0]) for x in r.execute('select payload from rows')]
def append(rows):
    with closing(sqlite3.connect(remote)) as r, r:
        r.executemany('insert into rows values (?)',[(json.dumps(x),) for x in rows])
    if sys.argv[3]=='crash':
        os._exit(23)
q.drain(read,append,limit=1000)
"""

class StressTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=str(Path(self.tmp.name)/'queue.db')
        self.remote=str(Path(self.tmp.name)/'remote.db')
        self.db=sqlite3.connect(self.path,timeout=30)
        self.addCleanup(self.db.close)
        self.q=Outbox(self.db,'test')
        with closing(sqlite3.connect(self.remote)) as r, r:
            r.execute('create table rows(payload text)')
    def fill(self,n):
        with self.db:
            for i in range(n):
                row=['']*len(HEADERS)
                row[2]=str(i)
                self.q.enqueue(row)
                self.q.enqueue(row)
    def worker(self,mode='normal'):
        return subprocess.Popen([sys.executable,'-c',WORKER,self.path,self.remote,mode])
    def counts(self):
        with closing(sqlite3.connect(self.remote)) as r, r:
            remote=r.execute('select count(*),count(distinct payload) from rows').fetchone()
        return remote,self.db.execute('select count(*) from export_queue where done=0').fetchone()[0]
    def test_volume_and_concurrent_workers(self):
        self.fill(4000)
        workers=[self.worker() for _ in range(4)]
        try:
            for p in workers:
                self.assertEqual(p.wait(timeout=60),0)
        finally:
            for p in workers:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        self.assertEqual(self.counts(),((4000,4000),0))
    def test_abrupt_exit_after_remote_commit(self):
        self.fill(100)
        p=self.worker('crash')
        try:
            self.assertEqual(p.wait(timeout=60),23)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
        self.assertEqual(self.counts(),((100,100),100))
        p=self.worker()
        try:
            self.assertEqual(p.wait(timeout=60),0)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
        self.assertEqual(self.counts(),((100,100),0))
    def test_network_failure_before_write(self):
        self.fill(100)
        now=[100]
        q=Outbox(self.db,'test',lambda:now[0])
        sheet=[list(HEADERS)]
        def fail(rows):
            raise ConnectionError('simulated outage')
        with self.assertRaises(ConnectionError):
            q.drain(lambda:sheet,fail)
        self.assertEqual(q.drain(lambda:sheet,sheet.extend),0)
        now[0]+=2
        self.assertEqual(q.drain(lambda:sheet,sheet.extend),100)
        self.assertEqual(len(sheet),101)
