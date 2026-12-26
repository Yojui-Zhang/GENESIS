"""Single bounded fresh consumer, or project-free preflight."""
from copy import deepcopy
import os
import resource
import stat
import sys
import time

sys.path.insert(0,"/src/research/rd01/cold")
sys.path.insert(0,"/src/research/i1_cloud_integration_review")
from run_passive_check import boundary
from codec import CAP, canonical, decode, sha


def preproject():
    assert not any(n == "genesis_lite" or n.startswith("genesis_lite.") for n in sys.modules)
    assert not any(n in sys.modules for n in ("continuation","shared_loop","mission_policy","encounter"))
    # No prior raw archive, study/expected tails or host output tree in the worker.
    for path in ("/src/research/rd01/mission/originals",
                 "/src/research/rd01/mission/study.py",
                 "/src/research/rd01/mission/RESULT.md"):
        assert not os.path.exists(path)


def emit(value):
    print(canonical(value).decode("ascii"),flush=True)


def load(digest):
    path="/input/checkpoint.json"
    assert os.listdir("/input") == ["checkpoint.json"]
    assert os.statvfs(path).f_flag & os.ST_RDONLY
    fd=os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and 0<st.st_size<=CAP and not st.st_mode & 0o222
        payload=f.read(CAP+1)
        assert len(payload)==st.st_size
    preproject()
    data=decode(payload,digest)
    original=canonical(data)

    def reject(case, candidate, candidate_digest, reason):
        preproject()
        try:
            decode(candidate,candidate_digest)
        except ValueError as exc:
            assert str(exc)==reason
        else:
            raise AssertionError("negative accepted: "+case)
        preproject()
        assert canonical(data)==original==payload and sha(payload)==digest
        emit(dict(kind="negative", case=case, result=reason,
                  matching_candidate_digest=sha(candidate)==candidate_digest,
                  project_imported=False, solver_calls=0, proposal_calls=0,
                  original_unchanged=True))

    reject("truncation", payload[:-1], digest, "REJECT_DIGEST")
    altered=deepcopy(data)
    altered["roots"][0]["A_private"]["last"]=altered["roots"][0]["A_prefix"][3]
    candidate=canonical(altered)
    reject("A_already_consumed_cut", candidate, sha(candidate), "REJECT_PHASE_A")
    altered=deepcopy(data)
    altered["roots"][0]["B_private"]["pending"]=0
    candidate=canonical(altered)
    reject("B_wrong_pending_H", candidate, sha(candidate), "REJECT_PHASE_B")
    altered=deepcopy(data)
    for field in ("visited","completed","first_visit","first_completion"):
        altered["roots"][1]["B_private"][field]=altered["roots"][0]["B_private"][field]
    candidate=canonical(altered)
    reject("Q_inconsistent_positive_milestone", candidate, sha(candidate), "REJECT_MILESTONE")

    preproject()
    assert canonical(data)==payload
    emit(dict(kind="checkpoint_read", bytes=len(payload), sha256=digest, ro=True,
              project_imported=False))
    return data


if __name__=="__main__":
    start=time.monotonic()
    boundary()
    preproject()
    if sys.argv[1:]==["--preflight"]:
        assert not os.path.exists("/input")
        print("PREFLIGHT ONLY; no project imports",flush=True)
        sys.exit(0)
    assert len(sys.argv)==3 and sys.argv[1]=="--consume"
    data=load(sys.argv[2])
    # No project module is imported before all pure decode controls close.
    sys.path.insert(0,"/src")
    sys.path.insert(0,"/src/research/i1_local_encounter_loop")
    sys.path.insert(0,"/src/research/i1_shared_individual_loop")
    sys.path.insert(0,"/src/research/rd01/mission")
    from continuation import consume
    consume(data)
    assert "torch" not in sys.modules
    print("peak_rss_kib=",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "elapsed_s=",time.monotonic()-start,flush=True)
