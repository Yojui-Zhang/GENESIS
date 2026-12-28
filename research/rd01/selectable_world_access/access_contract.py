"""E111 strict caller-selectable one-operation contract, stdlib only."""
from copy import deepcopy
from hashlib import sha256
import re
from checkpoint_contract import canon,h,parse,eq,fields,validate_checkpoint
CP_SHA="2885b233d15dcf16123362410c588ec937e88211496ffbf05ae224d3bdba815f"
CP_SIZE=12483
ROOT_SHA="1383a7bc35f23277e2946c514411a77fff95e331c1eead09419167d84efa9cda"
WORLD10="87519da02dfea0fa5f5551fd58975de22e7d9758d277d2da7aabe75750e4aa7b"
LEDGER10="a7f4ddad26a6178c8ea678e40df8b88238966000d898acd51918439f0ab47de0"
RELEASE10="ea4f79e23fb8719bd5bb4faf6b637f67eb43d490b51aa6ebd8a64dc31898be7c"
STATIONS=("C","D","E")
REQUEST_FIELDS="schema action station nonce phase source_tick checkpoint_sha256 source_world_sha256 source_ledger_sha256 source_own_sha256 source_access_sha256 source_access_revision".split()

def root_access(c):
    return dict(schema="E110-access-v1",revision=0,stations=[["C","OPEN"],["D","OPEN"],["E","OPEN"]],
                parent=None,source=dict(tick=c["tick"],checkpoint_sha256=CP_SHA,world_sha256=c["world_sha"],
                    ledger_sha256=c["ledger_sha"],own_sha256=c["own_sha"]),event_sha256=None)

def is_open(access,station):
    # This bounded controller governs only three extant stations, not owner bodies.
    return dict(access["stations"]).get(station)=="OPEN"

def request_from_access(access,station,nonce):
    assert h(access)==ROOT_SHA and access["revision"]==0
    assert type(station) is str and station in STATIONS and is_open(access,station)
    assert type(nonce) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,32}",nonce)
    src=access["source"]
    return dict(schema="E111-caller-close-v1",action="CLOSE",station=station,nonce=nonce,
        phase="AFTER_NEXT_SETTLEMENT",source_tick=src["tick"],checkpoint_sha256=src["checkpoint_sha256"],
        source_world_sha256=src["world_sha256"],source_ledger_sha256=src["ledger_sha256"],source_own_sha256=src["own_sha256"],
        source_access_sha256=h(access),source_access_revision=0)

def expected_request(c,access,station,nonce):
    eq(access,root_access(c))
    return request_from_access(access,station,nonce)

def validate_inputs(cp_raw,cp_want,command_raw,command_want):
    assert len(cp_raw)==CP_SIZE and cp_want==CP_SHA
    c=validate_checkpoint(cp_raw,cp_want)
    assert 0<len(command_raw)<=2048 and sha256(command_raw).hexdigest()==command_want
    command=parse(command_raw);fields(command,REQUEST_FIELDS)
    access=root_access(c)
    eq(command,expected_request(c,access,command["station"],command["nonce"]))
    return c,access,command

def check_transition(access,command,child,receipt,tick,world,ledger,release):
    # Independent exact expected shape and only-selected target check.
    target=command["station"]
    event=dict(schema="E110-access-event-v1",operation_sha256=h(command),parent_access_sha256=h(access),
               station=target,before="OPEN",after="CLOSED",effective_tick=tick,
               world_sha256=world,ledger_sha256=ledger,release_source=release)
    eq(receipt,dict(event=event,event_sha256=h(event),new_access_sha256=h(child)))
    eq(child,dict(schema="E110-access-v1",revision=1,
                  stations=[[name,"CLOSED" if name==target else state] for name,state in access["stations"]],
                  parent=h(access),source=dict(tick=tick,world_sha256=world,ledger_sha256=ledger,release_source=release),
                  event_sha256=h(event)))
    eq([name for name in STATIONS if not is_open(child,name)],[target])

def stage_close(access,command,tick,world,ledger,release):
    fields(command,REQUEST_FIELDS)
    eq(command,request_from_access(access,command["station"],command["nonce"]))
    assert tick==command["source_tick"]+1==10
    eq([world,ledger,release],[WORLD10,LEDGER10,RELEASE10])
    target=command["station"]
    event=dict(schema="E110-access-event-v1",operation_sha256=h(command),parent_access_sha256=h(access),
               station=target,before="OPEN",after="CLOSED",effective_tick=tick,
               world_sha256=world,ledger_sha256=ledger,release_source=release)
    stations=[[name,("CLOSED" if name==target else old)] for name,old in access["stations"]]
    child=dict(schema="E110-access-v1",revision=1,stations=stations,parent=h(access),
               source=dict(tick=tick,world_sha256=world,ledger_sha256=ledger,release_source=release),
               event_sha256=h(event))
    receipt=dict(event=event,event_sha256=h(event),new_access_sha256=h(child))
    check_transition(access,command,child,receipt,tick,world,ledger,release)
    return child,receipt

def detached_checks(cp_raw,cp_want,command_raw,command_want):
    """Preflight only: no actual caller/control effect, no native/actor."""
    c,access,actual=validate_inputs(cp_raw,cp_want,command_raw,command_want)
    start=canon(access)
    diagnostics=[]
    # These are detached hypothetical command records, never issued by caller.
    for station in STATIONS:
        op=expected_request(c,access,station,actual["nonce"])
        raw=canon(op);op_sha=sha256(raw).hexdigest()
        _,a,b=validate_inputs(cp_raw,cp_want,raw,op_sha)
        child,receipt=stage_close(a,b,10,WORLD10,LEDGER10,RELEASE10)
        check_transition(a,b,child,receipt,10,WORLD10,LEDGER10,RELEASE10)
        diagnostics.append(dict(test="DETACHED_VALID_TARGET",station=station,request_sha256=op_sha,
            child_sha256=h(child),closed=[x for x in STATIONS if not is_open(child,x)]))
        assert canon(a)==start
    def rejected(label,record,call):
        try:call()
        except (AssertionError,ValueError):
            diagnostics.append(dict(test=label,digest=h(record),rejected=True))
        else:raise AssertionError("detached invalid admitted: "+label)
    for label,key,value in (("INVALID_TARGET","station","A"),("STALE_ACCESS_REVISION","source_access_revision",1),
                            ("STALE_WORLD_SOURCE","source_world_sha256","0"*64),("WRONG_PHASE","phase","BEFORE_SETTLEMENT"),
                            ("STALE_SOURCE_TICK","source_tick",8),("INVALID_NONCE","nonce","!")):
        bad=deepcopy(actual);bad[key]=value;raw=canon(bad);want=sha256(raw).hexdigest()
        rejected(label,bad,lambda:validate_inputs(cp_raw,cp_want,raw,want))
    child,receipt=stage_close(access,actual,10,WORLD10,LEDGER10,RELEASE10)
    rejected("REPEAT_ON_CHILD",child,lambda:stage_close(child,actual,10,WORLD10,LEDGER10,RELEASE10))
    polluted=deepcopy(child)
    for station in polluted["stations"]:
        if station[0]!=actual["station"]:
            station[1]="CLOSED"
            break
    rehashed=deepcopy(receipt);rehashed["new_access_sha256"]=h(polluted)
    rejected("NONSELECTED_POLLUTION",polluted,
             lambda:check_transition(access,actual,polluted,rehashed,10,WORLD10,LEDGER10,RELEASE10))
    assert canon(access)==start
    return dict(kind="DETACHED_CONTRACT_ONLY",native_calls=0,actor_calls=0,actual_effects=0,checks=diagnostics)
