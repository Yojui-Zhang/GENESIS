"""JCO01 immutable inputs, no world import."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT=Path("/tmp/genesis-dot-i1-joint-causal-order-01")
HERE=ROOT/"research/i1_joint_causal_order"
REFERENCE=ROOT/"research/i1_virtual_route_data"
BASE="43ec4b5cfc637b99acd8b9eb8932d04ca5672365"
PRE="f20ed46228937167daa984948c1c917df2b31fc8"
PYTHON=Path("/home/es912/miniconda3/bin/python3.12")
VENV_SITE=Path("/home/6T_HDD/GENESIS_Model/.venv/lib/python3.12/site-packages")
BASE_SITE=Path("/home/es912/miniconda3/lib/python3.12/site-packages")
CODE_KEYS={"README.md","SOURCE_MANIFEST.json","FREEZE.md","policy.py","verify.py",
           "integrity.py","probe.py","launch.py","run_probe.sh"}
SOURCE_KEYS={"genesis_lite/__init__.py","genesis_lite/schema.py",
             "genesis_lite/world/__init__.py","genesis_lite/world/autonomy.py",
             "genesis_lite/world/contracts.py","genesis_lite/world/geometry.py",
             "genesis_lite/world/mesh.py","genesis_lite/world/physics.py",
             "genesis_lite/world/sdf.py"}
REFERENCE_KEYS={
    'research/i1_cross_mechanism_transfer/FREEZE.md',
    'research/i1_cross_mechanism_transfer/FREEZE_MANIFEST.json',
    'research/i1_cross_mechanism_transfer/README.md',
    'research/i1_cross_mechanism_transfer/RECEIPT_METADATA.json',
    'research/i1_cross_mechanism_transfer/RESULT_CLOSE.md',
    'research/i1_cross_mechanism_transfer/SOURCE_MANIFEST.json',
    'research/i1_cross_mechanism_transfer/integrity.py',
    'research/i1_cross_mechanism_transfer/launch.py',
    'research/i1_cross_mechanism_transfer/policy.py',
    'research/i1_cross_mechanism_transfer/probe.py',
    'research/i1_cross_mechanism_transfer/run_probe.sh',
    'research/i1_cross_mechanism_transfer/verify.py',
    'research/i1_virtual_adaptive_control/RESULT_CLOSE.md',
    'research/i1_virtual_route_data/ENV_MANIFEST.json',
    'research/i1_virtual_route_data/FREEZE_MANIFEST.json',
    'research/i1_virtual_route_data/RESULT_CLOSE.md',
    'research/i1_virtual_route_data/SOURCE_MANIFEST.json',
    'research/i1_virtual_route_data/guard.py',
    'research/i1_virtual_route_recurrence/RESULT_CLOSE.md',
    'research/i1_virtual_servo_inquiry/RESULT_CLOSE.md',
}
AUTHORITY_KEYS={"AGENTS.md","HANDOFF.md","PROJECT_PLAN.md","docs/ARCHITECTURE_LOCK.md","docs/I1_AUTHORITY.md"}


def unique_dict(seq):
    out={}
    for key,value in seq:
        assert key not in out,"duplicate manifest key"
        out[key]=value
    return out


def load(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique_dict)


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_hashes(mapping,keys,root):
    assert len(mapping)==len(keys) and set(mapping)==keys
    for key,value in mapping.items():
        assert isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value)
        p=root/key
        assert p.resolve()==p and p.is_file() and digest(p)==value


def verify_inputs():
    assert Path(__file__).resolve()==HERE/"integrity.py"
    f=load(HERE/"FREEZE_MANIFEST.json")
    assert set(f)=={"base","prereg","sha256"} and f["base"]==BASE and f["prereg"]==PRE
    check_hashes(f["sha256"],CODE_KEYS,HERE)
    s=load(HERE/"SOURCE_MANIFEST.json")
    assert set(s)=={"base","project_source_sha256","reference_sha256","authority_sha256"} and s["base"]==BASE
    check_hashes(s["project_source_sha256"],SOURCE_KEYS,ROOT)
    check_hashes(s["reference_sha256"],REFERENCE_KEYS,ROOT)
    check_hashes(s["authority_sha256"],AUTHORITY_KEYS,ROOT)
    return {"freeze_sha256":digest(HERE/"FREEZE_MANIFEST.json"),
            "source_manifest_sha256":digest(HERE/"SOURCE_MANIFEST.json"),
            "project_source_sha256":s["project_source_sha256"]}


def verify_environment():
    assert sys.version_info[:3]==(3,12,2) and Path(sys.executable).resolve()==PYTHON
    assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
    assert len(os.sched_getaffinity(0))==1
    paths={"python":PYTHON,
           "numpy":BASE_SITE/"numpy-2.1.3.dist-info/METADATA",
           "pydantic":VENV_SITE/"pydantic-2.14.4.dist-info/METADATA",
           "pydantic_core":VENV_SITE/"pydantic_core-2.50.5.dist-info/METADATA",
           "annotated_types":VENV_SITE/"annotated_types-0.8.0.dist-info/METADATA",
           "typing_extensions":VENV_SITE/"typing_extensions-4.16.0.dist-info/METADATA",
           "typing_inspection":VENV_SITE/"typing_inspection-0.4.5.dist-info/METADATA"}
    env=load(REFERENCE/"ENV_MANIFEST.json")
    assert set(env)=={"sha256"} and len(env["sha256"])==7 and set(env["sha256"])==set(paths)
    for name,path in paths.items():
        h=env["sha256"][name]
        assert isinstance(h,str) and re.fullmatch(r"[0-9a-f]{64}",h) and digest(path)==h
    return env["sha256"]


def write_all(fd,raw):
    view=memoryview(raw)
    while view:
        n=os.write(fd,view)
        if n<=0:
            raise OSError("zero write")
        view=view[n:]
