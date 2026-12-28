"""E110 strict one-operation control contract, stdlib only."""
from hashlib import sha256
from checkpoint_contract import canon,h,parse,eq,fields,validate_checkpoint
CP_SHA="2885b233d15dcf16123362410c588ec937e88211496ffbf05ae224d3bdba815f"
CP_SIZE=12483
WORLD10="87519da02dfea0fa5f5551fd58975de22e7d9758d277d2da7aabe75750e4aa7b"
LEDGER10="a7f4ddad26a6178c8ea678e40df8b88238966000d898acd51918439f0ab47de0"
RELEASE10="ea4f79e23fb8719bd5bb4faf6b637f67eb43d490b51aa6ebd8a64dc31898be7c"
REQUEST_FIELDS="schema action station nonce phase source_tick checkpoint_sha256 source_world_sha256 source_ledger_sha256 source_own_sha256 source_access_sha256 source_access_revision".split()

def root_access(c):
    return dict(schema="E110-access-v1",revision=0,stations=[["C","OPEN"],["D","OPEN"],["E","OPEN"]],
                parent=None,source=dict(tick=c["tick"],checkpoint_sha256=CP_SHA,world_sha256=c["world_sha"],
                    ledger_sha256=c["ledger_sha"],own_sha256=c["own_sha"]),event_sha256=None)

def expected_request(c,access):
    return dict(schema="E110-caller-close-v1",action="CLOSE",station="C",nonce="E110-CLOSE-C-01",
        phase="AFTER_NEXT_SETTLEMENT",source_tick=9,checkpoint_sha256=CP_SHA,
        source_world_sha256=c["world_sha"],source_ledger_sha256=c["ledger_sha"],source_own_sha256=c["own_sha"],
        source_access_sha256=h(access),source_access_revision=0)

def validate_inputs(cp_raw,cp_want,command_raw,command_want):
    assert len(cp_raw)==CP_SIZE and cp_want==CP_SHA
    c=validate_checkpoint(cp_raw,cp_want)
    assert 0<len(command_raw)<=2048 and sha256(command_raw).hexdigest()==command_want
    command=parse(command_raw);fields(command,REQUEST_FIELDS)
    access=root_access(c)
    eq(command,expected_request(c,access))
    return c,access,command

def is_open(access,station):
    # This bounded controller governs only three extant stations, not owner bodies.
    return dict(access["stations"]).get(station)=="OPEN"

def stage_close(access,command,tick,world,ledger,release):
    assert access["revision"]==0 and is_open(access,"C")
    eq(command,dict(schema="E110-caller-close-v1",action="CLOSE",station="C",nonce="E110-CLOSE-C-01",
        phase="AFTER_NEXT_SETTLEMENT",source_tick=access["source"]["tick"],
        checkpoint_sha256=access["source"]["checkpoint_sha256"],source_world_sha256=access["source"]["world_sha256"],
        source_ledger_sha256=access["source"]["ledger_sha256"],source_own_sha256=access["source"]["own_sha256"],
        source_access_sha256=h(access),source_access_revision=0))
    assert tick==command["source_tick"]+1==10
    eq([world,ledger,release],[WORLD10,LEDGER10,RELEASE10])
    event=dict(schema="E110-access-event-v1",operation_sha256=h(command),parent_access_sha256=h(access),
               station="C",before="OPEN",after="CLOSED",effective_tick=tick,
               world_sha256=world,ledger_sha256=ledger,release_source=release)
    child=dict(schema="E110-access-v1",revision=1,stations=[["C","CLOSED"],["D","OPEN"],["E","OPEN"]],
               parent=h(access),source=dict(tick=tick,world_sha256=world,ledger_sha256=ledger,release_source=release),
               event_sha256=h(event))
    return child,dict(event=event,event_sha256=h(event),new_access_sha256=h(child))
