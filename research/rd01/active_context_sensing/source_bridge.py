"""Exact source-definition selection: no external package import or source main."""
import ast
from hashlib import sha256
import math
from pathlib import Path
from types import SimpleNamespace
import warnings

SOURCE="rocksample_problem.py"
LICENSE="LICENSE.pomdp-py"
SOURCE_SHA="fa3986de70a1206e004550714c5b81c9ebc67b110460776e1286fdc9af0b44cb"
LICENSE_SHA="9ccee3304fa430b96ba361ec5aa7e9bbf0e18e2226dbf2371e617afa1d3b1173"

# These exact source AST members are sufficient for the admitted generator and
# T -> reward -> commit -> O path. No other original method is selected.
CLASSES={
    "RockType":("GOOD","BAD","invert","random"),
    "State":("__init__",),
    "Action":("__init__",),
    "MoveAction":("EAST","WEST","NORTH","SOUTH","__init__"),
    "SampleAction":("__init__",),
    "CheckAction":("__init__",),
    "Observation":("__init__",),
    "RSTransitionModel":("__init__","_move_or_exit","sample"),
    "RSObservationModel":("__init__","sample"),
    "RSRewardModel":("__init__","sample"),
    "RockSampleProblem":("random_free_location","in_exit_area","generate_instance"),
}
MOVES=("MoveEast","MoveWest","MoveNorth","MoveSouth")
BASES=("State","Action","Observation","TransitionModel","ObservationModel","RewardModel","POMDP")


def selected_ast(data):
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore",message=r"invalid escape sequence.*",category=SyntaxWarning)
        source=ast.parse(data,filename=SOURCE)
    selected=[]
    seen=[]
    for node in source.body:
        if isinstance(node,ast.FunctionDef) and node.name=="euclidean_dist":
            selected.append(node)
            seen.append(node.name)
        elif isinstance(node,ast.ClassDef) and node.name in CLASSES:
            allowed=CLASSES[node.name]
            keep=[]
            names=[]
            for member in node.body:
                if isinstance(member,ast.FunctionDef):
                    name=member.name
                elif isinstance(member,ast.Assign) and len(member.targets)==1 and isinstance(member.targets[0],ast.Name):
                    name=member.targets[0].id
                else:
                    # Only original docstring retained; other methods deliberately unselected.
                    if isinstance(member,ast.Expr) and isinstance(member.value,ast.Constant) and isinstance(member.value.value,str):
                        keep.append(member)
                    continue
                if name in allowed:
                    keep.append(member)
                    names.append(name)
            assert set(names)==set(allowed) and len(names)==len(allowed)
            node.body=keep
            selected.append(node)
            seen.append(node.name)
        elif isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in MOVES:
            selected.append(node)
            seen.append(node.targets[0].id)
    assert set(seen)==set(CLASSES)|set(MOVES)|{"euclidean_dist"} and len(seen)==len(CLASSES)+len(MOVES)+1
    module=ast.Module(body=selected,type_ignores=[])
    assert not any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in ast.walk(module))
    return module


def load():
    folder=Path(__file__).resolve().parent
    data=(folder/SOURCE).read_bytes()
    license_data=(folder/LICENSE).read_bytes()
    assert len(data)==18799 and sha256(data).hexdigest()==SOURCE_SHA
    assert len(license_data)==1074 and sha256(license_data).hexdigest()==LICENSE_SHA
    module=selected_ast(data)
    # Distinct inert bases; this object is not a module, not installed, and
    # never entered in sys.modules. Do not instantiate the source POMDP.
    bases=SimpleNamespace(**{name:type(name,(),{}) for name in BASES})
    # Source selected definitions need only these builtins and math/random
    # references. The evaluator assigns a per-root/per-arm private Random.
    safe={k:v for k,v in {
        "__build_class__":__build_class__,"type":type,"tuple":tuple,"list":list,
        "set":set,"range":range,"len":len,"int":int,"str":str,"bool":bool,
        "min":min,"max":max,"pow":pow,"super":super,"staticmethod":staticmethod,
        "isinstance":isinstance,"ValueError":ValueError,"NotImplementedError":NotImplementedError,
    }.items()}
    ns={"__name__":"exact_rocksample_definitions","__builtins__":safe,"pomdp_py":bases,"math":math}
    # Actual worker only, after exact source verification and boundary.
    exec(compile(module,SOURCE,"exec"),ns)
    return ns,sha256(ast.dump(module,include_attributes=False).encode()).hexdigest()
