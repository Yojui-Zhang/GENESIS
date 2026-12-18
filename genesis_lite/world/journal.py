from __future__ import annotations
from pathlib import Path
from contextlib import closing
import sqlite3,json
from .timeline import Timeline


def dumps(x:object)->str:return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def connect(path:Path)->sqlite3.Connection:
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=10.);db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA synchronous=FULL')
    return db


def save_journal(path:Path,timeline:Timeline)->None:
    raw=timeline.dump();base={k:raw[k] for k in ('version','backend','backend_options','region_size','initial','root')};cursor={k:raw[k] for k in ('head','tick','branches','branch_ticks')}
    with closing(connect(path)) as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS keyframes (head TEXT NOT NULL,tick INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(head,tick));
        CREATE TABLE IF NOT EXISTS cursor (id INTEGER PRIMARY KEY CHECK(id=1),payload TEXT NOT NULL);''')
        with db:
            db.execute('BEGIN IMMEDIATE');old=db.execute('SELECT payload FROM metadata WHERE id=1').fetchone()
            if old is None:db.execute('INSERT INTO metadata VALUES(1,?)',(dumps(base),))
            elif old[0]!=dumps(base):raise ValueError('journal belongs to another root or backend')
            for e in raw['events']:
                payload=dumps(e);existing=db.execute('SELECT payload FROM events WHERE event_id=?',(e['id'],)).fetchone()
                if existing is None:db.execute('INSERT INTO events(event_id,payload) VALUES(?,?)',(e['id'],payload))
                elif existing[0]!=payload:raise ValueError('journal event hash conflict')
            for k in raw['keyframes']:
                payload=dumps(k);existing=db.execute('SELECT payload FROM keyframes WHERE head=? AND tick=?',(k['head'],k['tick'])).fetchone()
                if existing is None:db.execute('INSERT INTO keyframes VALUES(?,?,?)',(k['head'],k['tick'],payload))
                elif existing[0]!=payload:raise ValueError('journal replay keyframe conflict')
            db.execute('INSERT INTO cursor VALUES(1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(dumps(cursor),))
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')


def read_journal(path:Path)->dict:
    if not path.is_file():raise FileNotFoundError(path)
    # Read-only mode cannot accidentally create an empty database.
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=10.)) as db:
        db.execute('BEGIN')
        meta=db.execute('SELECT payload FROM metadata WHERE id=1').fetchone();cursor=db.execute('SELECT payload FROM cursor WHERE id=1').fetchone()
        if not meta or not cursor:raise ValueError('incomplete journal')
        return {**json.loads(meta[0]),**json.loads(cursor[0]),'events':[json.loads(r[0]) for r in db.execute('SELECT payload FROM events ORDER BY seq')],'keyframes':[json.loads(r[0]) for r in db.execute('SELECT payload FROM keyframes ORDER BY head,tick')]}
