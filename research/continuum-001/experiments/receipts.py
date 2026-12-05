"""A local, synthetic effect sink plus durable coordinator outbox for recovery tests."""
import hashlib
import json
from contextlib import contextmanager
import sqlite3


class Refused(RuntimeError):
    pass


def encoded(payload):
    return json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False)


@contextmanager
def transaction(path):
    conn=sqlite3.connect(path,timeout=4,isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


class Sink:
    def __init__(self,path):
        self.path=path
        with transaction(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS authority (scope TEXT PRIMARY KEY, epoch INTEGER)")
            db.execute("""CREATE TABLE IF NOT EXISTS effects (
                       scope TEXT, id TEXT, epoch INTEGER, digest TEXT, payload TEXT,
                       PRIMARY KEY(scope,id))""")

    def authorize_epoch(self,scope,prior,new,old_writers_gone):
        if old_writers_gone is not True or new!=prior+1:
            raise Refused("no evidence of prior authority being drained")
        with transaction(self.path) as db:
            current=db.execute("SELECT epoch FROM authority WHERE scope=?",(scope,)).fetchone()
            if current is None and prior==-1:
                db.execute("INSERT INTO authority VALUES (?,?)",(scope,new))
            elif current==(prior,):
                db.execute("UPDATE authority SET epoch=? WHERE scope=?",(new,scope))
            else:
                raise Refused("unexpected epoch")

    def deliver(self,scope,key,epoch,payload):
        body=encoded(payload)
        digest=hashlib.sha256(body.encode()).hexdigest()
        with transaction(self.path) as db:
            row=db.execute("SELECT digest,epoch FROM effects WHERE scope=? AND id=?",(scope,key)).fetchone()
            if row is not None:
                if row[0]!=digest:
                    raise Refused("effect identity already used with a different payload")
                return {"digest":row[0],"epoch":row[1],"repeat":True}
            auth=db.execute("SELECT epoch FROM authority WHERE scope=?",(scope,)).fetchone()
            if auth!=(epoch,):
                raise Refused("write authority no longer valid")
            db.execute("INSERT INTO effects VALUES (?,?,?,?,?)",(scope,key,epoch,digest,body))
            return {"digest":digest,"epoch":epoch,"repeat":False}


class Outbox:
    def __init__(self,path):
        self.path=path
        with transaction(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS pending (
                       scope TEXT,id TEXT,epoch INTEGER,body TEXT,state TEXT,
                       PRIMARY KEY(scope,id))""")

    def stage(self,scope,key,epoch,payload):
        value=encoded(payload)
        with transaction(self.path) as db:
            row=db.execute("SELECT epoch,body FROM pending WHERE scope=? AND id=?",(scope,key)).fetchone()
            if row is None:
                db.execute("INSERT INTO pending VALUES (?,?,?,?,?)",(scope,key,epoch,value,"pending"))
            elif row!=(epoch,value):
                raise Refused("operation differs from durable intent")

    def dispatch(self,scope,key,sink,inject=lambda:None):
        with transaction(self.path) as db:
            row=db.execute("SELECT epoch,body,state FROM pending WHERE scope=? AND id=?",(scope,key)).fetchone()
        if row is None:
            raise Refused("unknown operation")
        epoch,body,state=row
        if state=="acknowledged":
            return "already_acknowledged"
        receipt=sink.deliver(scope,key,epoch,json.loads(body))
        inject()  # Simulates loss of the receipt after the destination has committed.
        if receipt["digest"]!=hashlib.sha256(body.encode()).hexdigest() or receipt["epoch"]!=epoch:
            raise Refused("receipt does not match the durable intent")
        with transaction(self.path) as db:
            db.execute("UPDATE pending SET state='acknowledged' WHERE scope=? AND id=?",(scope,key))
        return "recovered" if receipt["repeat"] else "committed"
