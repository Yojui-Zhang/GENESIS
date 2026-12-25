"""VRD02 fixed bounded single-child supervisor. No seed schedule calculation."""
import os
from pathlib import Path
import resource
import selectors
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from integrity import (ROOT,HERE,PYTHON,SEED_PATH,SEED_SHA,canonical,digest,load,verify_inputs,
                       seed_snapshot,write_all)

CAP=8*1024*1024
FILE_LIMIT=1048576
SMALL=65536
OVERHEAD=131072
NAMES={"trace0.bin":FILE_LIMIT,"trace1.bin":FILE_LIMIT,"result.json":SMALL,"stdout.bin":SMALL,
       "stderr.bin":SMALL,"launch.json":SMALL,"resource.json":SMALL}


def encoded(value):
    return canonical(value)+b"\n"


def write_receipt(fd,value):
    data=encoded(value)
    assert len(data)<=SMALL
    write_all(fd,data)
    os.fsync(fd)


def file_extent(out,name,fd):
    st=os.fstat(fd)
    try:
        there=os.stat(out/name,follow_symlinks=False)
        identity=(st.st_dev,st.st_ino)==(there.st_dev,there.st_ino)
    except OSError:
        identity=False
    valid=identity and st.st_uid==os.getuid() and stat.S_ISREG(st.st_mode) and st.st_nlink==1
    valid=valid and stat.S_IMODE(st.st_mode)==0o600 and st.st_size<=NAMES[name]
    return st,valid


def main():
    start=time.monotonic()
    assert len(sys.argv)==1 and Path(__file__).resolve()==HERE/"launch.py"
    assert sys.version_info[:3]==(3,12,2) and Path(sys.executable).resolve()==PYTHON
    assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE,(FILE_LIMIT,FILE_LIMIT))
    cpu=min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{cpu})
    assert os.sched_getaffinity(0)=={cpu}
    assert os.statvfs("/tmp").f_frsize==4096
    assert len(NAMES)==7 and len(NAMES)*FILE_LIMIT+OVERHEAD<CAP
    out=Path(tempfile.mkdtemp(prefix="genesis-vrd02.",dir="/tmp"))
    print("PRIVATE_ATTEMPT_DIRECTORY="+str(out),flush=True)
    assert stat.S_IMODE(out.stat().st_mode)==0o700
    fds={}
    for name in NAMES:
        fds[name]=os.open(out/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    child=None
    seedfd=None
    seed_pre=None
    cap_overflow=False
    timed_out=False
    launch_written=False
    error=None
    rc=None
    lengths={"stdout.bin":0,"stderr.bin":0}
    stage="integrity"
    try:
        inputs=verify_inputs()
        stage="seed_custody"
        seedfd=os.open(SEED_PATH,os.O_RDONLY|os.O_NOFOLLOW)
        seed_bytes,seed_pre=seed_snapshot(seedfd)
        del seed_bytes  # parent never computes any hidden schedule
        assert seed_pre["sha256"]==SEED_SHA
        write_receipt(fds["launch.json"],{"status":"ONE_ATTEMPT","stage":"verified_files_and_seed",
                      "cpu":cpu,"outer_timeout_s":87,"child_deadline_from_launcher_start_s":82,
                      "file_limit":FILE_LIMIT,"normal_caps":NAMES,"allocation_allowance":OVERHEAD,
                      "freeze_sha256":inputs["freeze_sha256"],
                      "source_manifest_sha256":inputs["source_manifest_sha256"],
                      "seed_commitment_sha256":inputs["seed_commitment_sha256"],
                      "seed_read_only_input":seed_pre,"network_requested":False})
        launch_written=True
        env={"HOME":str(out),"TMPDIR":str(out),"XDG_CACHE_HOME":str(out),"LANG":"C.UTF-8",
             "CUDA_VISIBLE_DEVICES":"","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1",
             "MKL_NUM_THREADS":"1","NUMEXPR_NUM_THREADS":"1","VRD02_BOUNDED_CHILD":"1"}
        stage="child"
        assert time.monotonic()-start<82
        child=subprocess.Popen([str(PYTHON),"-I","-S","-B",str(HERE/"probe.py"),
                                str(fds["trace0.bin"]),str(fds["trace1.bin"]),str(fds["result.json"]),str(seedfd)],
                               env=env,cwd=str(out),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE,pass_fds=(fds["trace0.bin"],fds["trace1.bin"],fds["result.json"],seedfd),
                               close_fds=True)
        with selectors.DefaultSelector() as sel:
            sel.register(child.stdout,selectors.EVENT_READ,"stdout.bin")
            sel.register(child.stderr,selectors.EVENT_READ,"stderr.bin")
            while sel.get_map() or child.poll() is None:
                elapsed=time.monotonic()-start
                if elapsed>=82 and not timed_out:
                    timed_out=True
                    if child.poll() is None:
                        child.kill()
                if elapsed>=84:
                    raise TimeoutError("capture cutoff")
                for key,_ in sel.select(timeout=0.05):
                    name=key.data
                    block=os.read(key.fileobj.fileno(),8192)
                    if not block:
                        sel.unregister(key.fileobj)
                        continue
                    remaining=SMALL-lengths[name]
                    if remaining:
                        keep=block[:remaining]
                        write_all(fds[name],keep)
                        lengths[name]+=len(keep)
                    if len(block)>remaining:
                        cap_overflow=True
                        if child.poll() is None:
                            child.kill()
            rc=child.wait(timeout=1)
        if child.stdout is not None:
            child.stdout.close()
        if child.stderr is not None:
            child.stderr.close()
        stage="audit_files"
    except BaseException as exc:
        error={"type":type(exc).__name__,"detail":str(exc)[:256]}
    finally:
        if child is not None and child.poll() is None:
            child.kill()
            try:
                rc=child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                error={"type":"UnreapedChild","detail":"outer timeout will kill process group"}
        if not launch_written and os.fstat(fds["launch.json"]).st_size==0:
            write_receipt(fds["launch.json"],{"status":"PRELAUNCH_FAILED","stage":stage,"cpu":cpu,
                                             "error":error,"seed_read_only_input":seed_pre})
        exact_names=set(os.listdir(out))==set(NAMES)
        normal_ok=exact_names
        files={}
        apparent=out.stat().st_size
        allocated=out.stat().st_blocks*512
        for name,fd in fds.items():
            if name=="resource.json":
                continue
            os.fsync(fd)
            st,valid=file_extent(out,name,fd)
            normal_ok=normal_ok and valid
            apparent+=st.st_size
            allocated+=st.st_blocks*512
            files[name]={"bytes":st.st_size,"allocated":st.st_blocks*512,
                         "valid":valid,"sha256":digest(out/name) if valid else None}
        rs_pre,resource_pre_valid=file_extent(out,"resource.json",fds["resource.json"])
        resource_pre_valid=resource_pre_valid and rs_pre.st_size==0
        seed_after=None
        seed_valid=False
        if seedfd is not None:
            try:
                seed_bytes,seed_after=seed_snapshot(seedfd)
                del seed_bytes
                seed_valid=seed_pre is not None and seed_after==seed_pre
            except BaseException as exc:
                error={"type":type(exc).__name__,"detail":"seed post-run custody failed"}
        normal_ok=normal_ok and resource_pre_valid and seed_valid
        normal_ok=normal_ok and apparent+SMALL+OVERHEAD<=CAP and allocated+SMALL+OVERHEAD<=CAP
        child_status=None
        if files["result.json"]["valid"] and files["result.json"]["bytes"]:
            try:
                child_status=load(out/"result.json").get("status")
            except Exception as exc:
                error={"type":type(exc).__name__,"detail":"invalid child receipt"}
        reaped=child is None or child.poll() is not None
        elapsed=time.monotonic()-start
        eligible=(rc==0 and error is None and not timed_out and not cap_overflow and normal_ok
                  and reaped and elapsed<85 and child_status=="COMPLETE_VRD02_ENGINEERING_RECORD")
        usage=resource.getrusage(resource.RUSAGE_CHILDREN)
        receipt={"status":"RUN_RC0_PENDING_INDEPENDENT_RECEIPT_AUDIT" if eligible else "INVALID_INCOMPLETE",
            "stage":stage,"child_exit":rc,"child_status":child_status,"error":error,
            "timed_out":timed_out,"pipe_overflow":cap_overflow,"child_reaped":reaped,
            "controller_wall_s":elapsed,"child_peak_rss_kib":usage.ru_maxrss,
            "child_user_s":usage.ru_utime,"child_system_s":usage.ru_stime,
            "all_fixed_names":exact_names,"normal_file_caps_ok":normal_ok,"own_files":files,
            "resource_pre_empty_valid":resource_pre_valid,"final_resource_self_audit_pending":True,
            "pre_resource_apparent_bytes":apparent,"pre_resource_allocated_bytes":allocated,
            "seed_before":seed_pre,"seed_after":seed_after,"seed_post_identity_and_hash_valid":seed_valid,
            "resource_allowance_bytes":SMALL+OVERHEAD,"retained_no_cleanup":True,"no_host_quota_claim":True}
        write_receipt(fds["resource.json"],receipt)
        final_apparent=out.stat().st_size
        final_allocated=out.stat().st_blocks*512
        final_files_valid=True
        resource_final_valid=False
        for name,fd in fds.items():
            st,valid=file_extent(out,name,fd)
            if name=="resource.json":
                valid=valid and st.st_size==len(encoded(receipt))
                resource_final_valid=valid
            else:
                valid=valid and st.st_size==files[name]["bytes"] and st.st_blocks*512==files[name]["allocated"]
            final_files_valid=final_files_valid and valid
            final_apparent+=st.st_size
            final_allocated+=st.st_blocks*512
        seed_apparent=0 if seed_after is None else seed_after["file_bytes"]+seed_after["dir_bytes"]
        seed_allocated=0 if seed_after is None else seed_after["file_allocated"]+seed_after["dir_allocated"]
        exact_final=(set(os.listdir(out))==set(NAMES) and final_files_valid and seed_valid
                     and final_apparent+seed_apparent<=CAP and final_allocated+seed_allocated<=CAP)
        for fd in fds.values():
            os.close(fd)
        if seedfd is not None:
            os.close(seedfd)
        final_status=receipt["status"] if exact_final else "INVALID_INCOMPLETE"
        print("OUTER_STATUS="+final_status+" child_reaped="+str(reaped)+
              " resource_final_valid="+str(resource_final_valid)+" all_final_files_valid="+str(final_files_valid)+
              " seed_readonly_valid="+str(seed_valid)+" apparent="+str(final_apparent)+
              " allocated="+str(final_allocated)+" seed_apparent="+str(seed_apparent)+
              " seed_allocated="+str(seed_allocated),flush=True)
        if not exact_final:
            print("FINAL_EXTENT_INVALID_INCOMPLETE",flush=True)
            return 1
        return 0 if eligible else 1

if __name__=="__main__":
    raise SystemExit(main())
