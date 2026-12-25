"""VRD02 exact static inputs and read-only seed FD checks, no world imports."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

ROOT=Path("/tmp/genesis-dot-i1-virtual-route-recurrence-02")
HERE=ROOT/"research/i1_virtual_route_recurrence"
REFERENCE=ROOT/"research/i1_virtual_route_data"
BASE="1b96a43ce67453e10aa59d083ce2996d7072ecdb"
PRE="a2f11c28695754e67c47409d3172c394929b5365"
SEED_SHA="a6494cd14bc0986a491fdd35ca39733f96a14a8cc1cc67791e45658f06015f1b"
SEED_PATH=Path("/tmp/genesis-vrd02-seed.qun5ll0u/seed.hex")
PYTHON=Path("/home/es912/miniconda3/bin/python3.12")
VENV_SITE=Path("/home/6T_HDD/GENESIS_Model/.venv/lib/python3.12/site-packages")
BASE_SITE=Path("/home/es912/miniconda3/lib/python3.12/site-packages")
CODE_KEYS={"README.md","SOURCE_MANIFEST.json","SEED_COMMITMENT.json","FREEZE.md",
           "policy.py","verify_dp.py","integrity.py","probe.py","launch.py","run_probe.sh"}
SOURCE_KEYS={"genesis_lite/__init__.py","genesis_lite/schema.py",
             "genesis_lite/world/__init__.py","genesis_lite/world/autonomy.py",
             "genesis_lite/world/contracts.py","genesis_lite/world/geometry.py",
             "genesis_lite/world/mesh.py","genesis_lite/world/physics.py",
             "genesis_lite/world/sdf.py"}
REFERENCE_KEYS={"research/i1_virtual_route_data/"+name for name in (
    "ENV_MANIFEST.json","FREEZE_MANIFEST.json","RESULT_CLOSE.md","SOURCE_MANIFEST.json",
    "actor.py","guard.py","launch.py","oracle.py","probe.py","run_probe.sh")}


def unique_dict(items):
    out={}
    for key,value in items:
        assert key not in out,"duplicate key"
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
    for key,expected in mapping.items():
        assert isinstance(expected,str) and re.fullmatch(r"[0-9a-f]{64}",expected)
        path=root/key
        assert path.resolve()==path and path.is_file() and digest(path)==expected


def verify_inputs():
    assert Path(__file__).resolve()==HERE/"integrity.py"
    manifest=load(HERE/"FREEZE_MANIFEST.json")
    assert set(manifest)=={"base","prereg","seed_sha256","sha256"}
    assert (manifest["base"],manifest["prereg"],manifest["seed_sha256"])==(BASE,PRE,SEED_SHA)
    check_hashes(manifest["sha256"],CODE_KEYS,HERE)
    source=load(HERE/"SOURCE_MANIFEST.json")
    assert set(source)=={"base","project_source_sha256","vrd01_reference_sha256"} and source["base"]==BASE
    check_hashes(source["project_source_sha256"],SOURCE_KEYS,ROOT)
    check_hashes(source["vrd01_reference_sha256"],REFERENCE_KEYS,ROOT)
    commitment=load(HERE/"SEED_COMMITMENT.json")
    assert set(commitment)=={"canonical_bytes","canonical_format","custody","custody_time_utc","prereg","sha256"}
    assert (commitment["canonical_bytes"],commitment["prereg"],commitment["sha256"])==(65,PRE,SEED_SHA)
    return {"freeze_sha256":digest(HERE/"FREEZE_MANIFEST.json"),
            "source_manifest_sha256":digest(HERE/"SOURCE_MANIFEST.json"),
            "seed_commitment_sha256":digest(HERE/"SEED_COMMITMENT.json"),
            "project_source_sha256":source["project_source_sha256"]}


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
        expected=env["sha256"][name]
        assert isinstance(expected,str) and re.fullmatch(r"[0-9a-f]{64}",expected) and digest(path)==expected
    return env["sha256"]


def seed_snapshot(fd):
    """Only invoked after explicit once-only launch. File remains read-only."""
    assert SEED_PATH.resolve()==SEED_PATH
    directory=SEED_PATH.parent.lstat()
    assert stat.S_ISDIR(directory.st_mode) and directory.st_uid==os.getuid() and stat.S_IMODE(directory.st_mode)==0o700
    before=os.fstat(fd)
    there=SEED_PATH.lstat()
    assert (before.st_dev,before.st_ino)==(there.st_dev,there.st_ino)
    assert stat.S_ISREG(before.st_mode) and before.st_uid==os.getuid() and before.st_nlink==1
    assert stat.S_IMODE(before.st_mode)==0o600 and before.st_size==65
    assert (fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE)==os.O_RDONLY
    os.lseek(fd,0,os.SEEK_SET)
    raw=os.read(fd,66)
    assert len(raw)==65 and re.fullmatch(rb"[0-9a-f]{64}\n",raw)
    assert hashlib.sha256(raw).hexdigest()==SEED_SHA
    after=os.fstat(fd)
    now=SEED_PATH.lstat()
    after_dir=SEED_PATH.parent.lstat()
    assert (before.st_dev,before.st_ino,before.st_uid,before.st_mode,before.st_nlink,
            before.st_size,before.st_blocks,before.st_mtime_ns,before.st_ctime_ns)==(
            after.st_dev,after.st_ino,after.st_uid,after.st_mode,after.st_nlink,
            after.st_size,after.st_blocks,after.st_mtime_ns,after.st_ctime_ns)
    assert (now.st_dev,now.st_ino)==(after.st_dev,after.st_ino)
    assert (directory.st_dev,directory.st_ino,directory.st_mode,directory.st_uid,
            directory.st_size,directory.st_blocks)==(
            after_dir.st_dev,after_dir.st_ino,after_dir.st_mode,after_dir.st_uid,
            after_dir.st_size,after_dir.st_blocks)
    info={"sha256":SEED_SHA,"file_bytes":after.st_size,"file_allocated":after.st_blocks*512,
          "dir_bytes":after_dir.st_size,"dir_allocated":after_dir.st_blocks*512,
          "read_only":True,"identity_verified":True}
    assert info["file_bytes"]+info["dir_bytes"]<=8192
    assert info["file_allocated"]+info["dir_allocated"]<=8192
    os.lseek(fd,0,os.SEEK_SET)
    return bytes.fromhex(raw[:-1].decode("ascii")),info


def write_all(fd,data):
    view=memoryview(data)
    while view:
        count=os.write(fd,view)
        if count<=0:
            raise OSError("zero write")
        view=view[count:]
