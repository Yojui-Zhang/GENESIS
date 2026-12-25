"""Read-only predicate attribution on retained T02 indexes, never a new admission."""
import argparse
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

IN = (
    ("jammy", "archive.ubuntu.com_ubuntu_dists_jammy_main_binary-amd64_Packages.xz",
     1394768, "37cb57f1554cbfa71c5a29ee9ffee18a9a8c1782bb0568e0874b7ff4ce8f9c11"),
    ("jammy-updates", "archive.ubuntu.com_ubuntu_dists_jammy-updates_main_binary-amd64_Packages.xz",
     4135764, "313d54ba94e4d98d1448471bb0d53dbffc8832fa1f3eca54c58d9f83860b9003"),
    ("jammy-security", "security.ubuntu.com_ubuntu_dists_jammy-security_main_binary-amd64_Packages.xz",
     3855216, "2592aed57813bdedd9a7e9e1f64d1cb24cf73b6178891aee6ab78e9212316e49"),
)
TARGET = {"qemu-system-x86": "amd64", "qemu-system-common": "amd64",
          "qemu-system-data": "all", "qemu-utils": "amd64"}
MIN_VERSION = "1:6.2+dfsg-2ubuntu6.30"
EXPECTED_EXPANDED = 51999513
FIELDS = ("Package", "Version", "Architecture", "Size", "Installed-Size", "SHA256",
          "Filename", "Depends", "Pre-Depends", "Source")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def retained(path, length, digest):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as f:
        a = os.fstat(f.fileno())
        require(stat.S_ISREG(a.st_mode) and a.st_size == length, "input type/size")
        raw = f.read(length+1)
        b = os.fstat(f.fileno())
        require((a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns,a.st_ctime_ns) ==
                (b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns,b.st_ctime_ns), "input identity changed")
    require(len(raw)==length and hashlib.sha256(raw).hexdigest()==digest, "input SHA")
    return raw


def compare(a, op, b, started):
    remain = 28-(time.monotonic()-started)
    require(remain>0, "diagnostic deadline")
    p = subprocess.run(["/usr/bin/dpkg", "--compare-versions", a, op, b],
                       env={"LC_ALL":"C","PATH":"/usr/bin:/bin"},
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=remain)
    require(p.returncode in (0,1) and not (p.stdout or p.stderr), "Debian comparator")
    return p.returncode==0


def run(root, started):
    candidate = {}; expanded = 0; verified = []
    require(os.getuid()==os.geteuid()!=0 and len(os.sched_getaffinity(0))==1, "nonroot/single CPU")
    require(root.is_absolute() and root.resolve()==root and root.is_dir(), "private retained input path")
    for suite,name,length,digest in IN:
        raw = retained(root/name,length,digest)
        row={}; prev=None
        with lzma.LZMAFile(io.BytesIO(raw),"rb") as stream:
            while True:
                require(time.monotonic()-started < 28, "diagnostic deadline")
                remain = EXPECTED_EXPANDED - expanded + 1
                require(remain>0, "expanded stream mismatch")
                line=stream.readline(min(remain,1024**2))
                expanded += len(line)
                require(expanded <= EXPECTED_EXPANDED and (not line or line.endswith(b"\n")), "expanded/line mismatch")
                if not line or not line.strip():
                    if row.get("Package") in TARGET and TARGET[row["Package"]]==row.get("Architecture"):
                        k=tuple(row.get(v) for v in ("Package","Version","Architecture"))
                        require(all(k),"target metadata missing")
                        if k in candidate:
                            old,pockets=candidate[k]
                            require(all(old.get(f)==row.get(f) for f in FIELDS), "target duplicate metadata differs")
                            require(suite not in pockets,"duplicate target tuple in same suite")
                            pockets.append(suite)
                        else:
                            candidate[k]=row,[suite]
                    row={}; prev=None
                    if not line: break
                else:
                    text=line.decode("utf-8","strict").rstrip("\n")
                    if text.startswith((" ","\t")):
                        if prev in FIELDS: row[prev]+=" "+text.strip()
                    else:
                        prev,sep,val=text.partition(":")
                        require(sep==":" and (not val or val.startswith(" ")), "malformed field")
                        if prev in FIELDS:
                            require(prev not in row,"duplicate package field")
                            row[prev]=val.lstrip(" ")
        verified.append({"suite":suite,"bytes":length,"sha256":digest})
    require(expanded==EXPECTED_EXPANDED,"expanded total differs")
    best={}; security_best={}; target_rows={name:[] for name in TARGET}
    for (name,version,arch), (row,pockets) in candidate.items():
        item={"version":version,"arch":arch,"source":row.get("Source"),"pockets":pockets,
              "size":row.get("Size"),"sha256":row.get("SHA256"),"filename":row.get("Filename")}
        target_rows[name].append(item)
        if name not in best or compare(version,"gt",best[name]["version"],started):
            best[name]=item
        if "jammy-security" in pockets and (name not in security_best or
                 compare(version,"gt",security_best[name]["version"],started)):
            security_best[name]=item
    require(set(best)==set(TARGET),"incomplete target inventory")
    x86=best["qemu-system-x86"]["version"]
    flags={"x86_at_least_earlier_CVE_minimum":compare(x86,"ge",MIN_VERSION,started),
           "all_best_versions_equal_x86":all(r["version"]==x86 for r in best.values()),
           "all_best_source_name_qemu":all((r["source"] or "").split(" ")[0]=="qemu" for r in best.values()),
           "x86_best_present_in_security": "jammy-security" in best["qemu-system-x86"]["pockets"]}
    security_sets = [{r["version"] for r in target_rows[n] if "jammy-security" in r["pockets"]}
                     for n in TARGET]
    return {"disposition":("DIAGNOSTIC_CONTRADICTION_HOLD" if all(flags.values()) else
                              "READ_ONLY_DIAGNOSTIC_ORIGINAL_STOP_UNCHANGED"),"verified_inputs":verified,
            "expanded_stream":expanded,"best":best,"security_best":security_best,
            "all_target_tuples":target_rows, "common_security_versions":sorted(set.intersection(*security_sets)),
            "compound_gate_predicates":flags}


def alarm(*_):
    raise RuntimeError("diagnostic deadline")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input-dir",required=True)
    start=time.monotonic();signal.signal(signal.SIGALRM,alarm);signal.alarm(28)
    try:
        data=run(Path(p.parse_args().input_dir),start)
        data["wall_s"]=time.monotonic()-start
        raw=(json.dumps(data,sort_keys=True)+"\n").encode()
        require(len(raw)<=60*1024,"diagnostic receipt bound")
        require(os.write(1,raw)==len(raw),"short receipt write")
        return 2 if data["disposition"]=="DIAGNOSTIC_CONTRADICTION_HOLD" else 0
    except Exception as e:
        raw=(json.dumps({"disposition":"DIAGNOSTIC_STOP_ORIGINAL_STOP_UNCHANGED",
                         "error":str(e)[:1024],"wall_s":time.monotonic()-start})+"\n").encode()
        os.write(1,raw)
        return 1
    finally:
        signal.alarm(0)


if __name__=="__main__":
    sys.exit(main())
