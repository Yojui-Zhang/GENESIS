"""Bounded stdlib-only actor-local projection format for RD01-E01."""
import hashlib
import json
from typing import NamedTuple

SCHEMA = "RD01-E01-own-v1"
ARCHIVE_COMMIT = "312a23f4809e92e7d9c2e2c6fee1c72f3e336614"
ARCHIVE_SHA = "ceffc122b69d95cc0e91b555632b27e2a28ed7f6537ac1228ad3c4a943f8f386"
ARCHIVE_SIZE = 326053
CAP = 256*1024
IDS = tuple("ABCD")


class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: int | None
    ray: int | None
    previous: str
    outcome: str | None
    amount: int | None


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_pairs(items):
    out = {}
    for k,v in items:
        need(k not in out, "duplicate_key")
        out[k] = v
    return out


def bad_constant(_):
    raise ValueError("nonfinite")


def parse(raw):
    return json.loads(raw.decode("utf-8","strict"), object_pairs_hook=unique_pairs,
                      parse_constant=bad_constant)


def keys(value, want):
    need(type(value) is dict and set(value) == set(want.split()), "schema")


def check_own(p, *, allow_missing=False):
    need(type(p) is Own and type(p.id) is str and p.id in IDS, "owner")
    need(type(p.tick) is int and 0 <= p.tick <= 4 and
         type(p.reserve) is int and 1 <= p.reserve <= 16 and p.alive is True, "clock_balance")
    for vec in (p.pose,p.velocity):
        need(type(vec) is tuple and len(vec)==3 and
             all(type(v) is int and abs(v)<=4096 for v in vec), "pose")
    need(p.local_stock is None or (type(p.local_stock) is int and p.local_stock in (0,1,4)),
         "stock_scope")
    need(p.ray is None, "ray_unavailable")
    if p.tick == 0:
        need(p.previous=="INIT" and p.outcome=="NONE" and type(p.amount) is int
             and p.amount==0, "init")
    else:
        need(p.previous=="COLLECT", "command")
        need(p.outcome in ("COLLECT_GRANTED","NO_STOCK","NOT_ELIGIBLE")
             or (allow_missing and p.outcome is None), "outcome")
        need((type(p.amount) is int and p.amount in (0,1))
             or (allow_missing and p.amount is None), "amount")
    return p


def packet(value):
    need(type(value) is list and len(value)==11 and
         type(value[4]) is list and type(value[5]) is list, "own_shape")
    return check_own(Own(*value[:4],tuple(value[4]),tuple(value[5]),*value[6:]))


def decode(raw,digest):
    need(type(raw) is bytes and 0 < len(raw) <= CAP and
         type(digest) is str and len(digest)==64 and
         all(c in "0123456789abcdef" for c in digest) and sha(raw)==digest, "digest")
    data=parse(raw)
    need(canonical(data)==raw, "noncanonical")
    keys(data,"schema archive_commit archive_sha256 scopes")
    need(data["schema"]==SCHEMA and data["archive_commit"]==ARCHIVE_COMMIT
         and data["archive_sha256"]==ARCHIVE_SHA, "source")
    scopes=data["scopes"]
    need(type(scopes) is list and len(scopes)==96, "scopes")
    for index,scope in enumerate(scopes):
        keys(scope,"scope init pairs")
        need(type(scope["scope"]) is int and scope["scope"]==index, "scope")
        current=packet(scope["init"])
        need(current.tick==0, "init")
        need(type(scope["pairs"]) is list and len(scope["pairs"])==4, "pairs")
        for step,pair in enumerate(scope["pairs"],1):
            keys(pair,"source tick command fresh")
            source,fresh=packet(pair["source"]),packet(pair["fresh"])
            need(type(pair["tick"]) is int and pair["tick"]==step-1
                 and pair["command"]=="COLLECT" and source==current
                 and source.tick==step-1 and fresh.tick==step
                 and fresh.id==source.id and fresh.previous==pair["command"],
                 "source_chain")
            current=fresh
    return data
