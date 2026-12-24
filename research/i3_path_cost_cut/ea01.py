"""Pure control of the actual old AgentState/account/decide functions.
No physics backend/Runtime/SQLite/IPC/torch/models imported or executed.
"""
from pathlib import Path
from fractions import Fraction as F
import ast
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from genesis_lite.world.autonomy import AgentState, account, decide

# Verify the pure import boundary; never load the research patch as a module.
for forbidden in ("sqlite3", "_sqlite3", "mujoco", "torch", "genesis_lite.runtime",
                  "genesis_lite.world.mujoco_backend", "genesis_lite.world.articulated"):
    assert forbidden not in sys.modules, ("unexpected dependency", forbidden)
assert Path(sys.modules[AgentState.__module__].__file__).resolve() == ROOT / "genesis_lite/world/autonomy.py"
assert len(sys.argv) == 2, "pass syntax-only patched copy"
patch_ast = ast.parse(Path(sys.argv[1]).read_text(), filename="mujoco_backend_candidate.py")
assert any(isinstance(n, ast.ClassDef) and n.name == "MujocoPhysics" for n in patch_ast.body)

# The fixed paths are supplied records, not simulated positions or actions.
FIXTURES = (
    ("stationary", (0, 0, 0), F(1), True),
    ("straight", (0, 1, 2), F(1), True),
    ("return", (0, 1, 0), F(1), True),
    ("prefix", (0, 1), F(1, 2), False),
)

def point(x):
    return (float(x), 0.0, 0.0)

def oracle(xs, arm, outer_closed):
    # Exact 1D arc-length of the supplied polyline, not implementation output.
    if arm == "segment":
        travel = sum((abs(F(b)-F(a)) for a,b in zip(xs,xs[1:])), F(0))
    elif outer_closed:
        travel = abs(F(xs[-1])-F(xs[0]))
    else:
        travel = F(0)
    energy = max(F(0), F(11,100)-F(2,100)*travel)
    return travel,energy,"rest" if energy < F(1,10) else "move"

def trial(name, xs, t, outer_closed, arm):
    a = AgentState(mode="seek",waypoints=[(10.0,0.0,0.0)],energy=.11,drain_per_meter=.02)
    acc_calls=0
    if arm == "segment":
        for x0,x1 in zip(xs,xs[1:]):
            account(a,point(x0),point(x1)); acc_calls+=1
    elif outer_closed:
        account(a,point(xs[0]),point(xs[-1])); acc_calls+=1
    d,e,want=oracle(xs,arm,outer_closed)
    # One identical decision opportunity per arm. No extra decisions at the
    # accounting boundaries, no backend / physics / future samples.
    out=tuple(float(x) for x in decide(a,point(xs[-1]),float(t)))
    assert math.isclose(a.distance,float(d),rel_tol=0,abs_tol=1e-12),(name,arm,"distance",a.distance,d)
    assert math.isclose(a.energy,float(e),rel_tol=0,abs_tol=1e-12),(name,arm,"energy",a.energy,e)
    assert a.intent==want and a.decisions==1 and a.next_decision==float(t)+.25,(name,arm,a.intent,a.decisions,a.next_decision)
    assert (out==(0.0,0.0,0.0))==(want=="rest"),(name,arm,out)
    result={"case":name,"arm":arm,"xs":list(xs),"decision_time":str(t),"outer_closed":outer_closed,
            "account_calls":acc_calls,"distance":a.distance,"energy":a.energy,"intent":a.intent,
            "decisions":a.decisions,"next_decision":a.next_decision,"desired":list(out),
            "oracle_distance":str(d),"oracle_energy":str(e),"oracle_intent":want}
    print(json.dumps(result,sort_keys=True,separators=(",",":")),flush=True)
    return result

for name,xs,t,outer_closed in FIXTURES:
    one=trial(name,xs,t,outer_closed,"outer")
    segments=trial(name,xs,t,outer_closed,"segment")
    changed=one["intent"]!=segments["intent"]
    assert changed==(name in ("return","prefix")),(name,changed)
print("PASS 4 fixed paired pure controls / 8 arms; 2 path/timing reversals, 2 same-cost positives; AST parse only; no backend/DB/IPC")
