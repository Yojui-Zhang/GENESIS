"""VM02-T01: exactly four opaque release objects, no extraction or execution."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time
import urllib.request

FPR = "0482D84022F52DF1C4E7CD43293ACD0907D9495A"
KEY = "https://alpinelinux.org/keys/ncopa.asc"
PREFIX = "https://dl-cdn.alpinelinux.org/alpine/v3.25/releases/x86_64/"
BASE = "alpine-minirootfs-3.25.1-x86_64.tar.gz"
RAW_CAP = 6*1024**2 - 512*1024
CONTROL_RECEIPT = 64*1024
RAW_DIAG = 160*1024
TIME = 55  # outer process-group limit 60 s incl receipt


def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Stage:
    def __init__(self, path, start):
        self.root, self.start = path, start
        self.home=path/"public-gpg"; self.home.mkdir(mode=0o700)
        self.receipt=(path/"receipt.jsonl").open("xb",buffering=0)
        self.received=self.receipt_bytes=self.diag_bytes=0

    def left(self):
        n=TIME-(time.monotonic()-self.start)
        check(n>0,"internal wall deadline")
        return n

    def log(self,event,final=False,**fields):
        raw=(json.dumps({"event":event,**fields},sort_keys=True)+"\n").encode()
        check(self.receipt_bytes+len(raw)<=CONTROL_RECEIPT-(0 if final else 4096),"receipt bound")
        check(self.receipt.write(raw)==len(raw),"short receipt write")
        os.fsync(self.receipt.fileno()); self.receipt_bytes+=len(raw)

    def fetch(self,url,name,limit,required_sha=None):
        self.log("start_object",url=url,cap=limit)
        dst=self.root/name; got=0
        request=urllib.request.Request(url,headers={"Accept-Encoding":"identity","Connection":"close",
                                                    "User-Agent":"GENESIS-VM02-T01"})
        opener=urllib.request.build_opener(NoRedirect())
        with dst.open("xb",buffering=0) as f:
            try:
                with opener.open(request,timeout=min(15,self.left())) as r:
                    check(r.status==200 and r.geturl()==url,"unexpected HTTP response")
                    cl=r.headers.get_all("Content-Length")
                    check(cl and len(cl)==1 and re.fullmatch("[0-9]{1,10}",cl[0]) and
                          not r.headers.get_all("Transfer-Encoding") and
                          r.headers.get("Content-Encoding","identity").lower()=="identity","HTTP framing")
                    expected=int(cl[0])
                    check(0<expected<=limit and self.received+expected<=RAW_CAP,"HTTP size bound")
                    while got<expected:
                        self.left()
                        buf=r.read(min(65536,expected-got))
                        check(buf,"short HTTP body"); got+=len(buf); self.received+=len(buf)
                        check(f.write(buf)==len(buf),"short stored write")
                    check(r.read(1)==b"","unexpected HTTP tail")
                os.fsync(f.fileno())
                check(dst.stat().st_size==got==expected,"stored size discrepancy")
                if required_sha:
                    check(sha(dst)==required_sha,"archive pinned sidecar hash discrepancy")
            finally:
                os.fsync(f.fileno())
                self.log("object_receipt",name=name,received=got,persisted=dst.stat().st_size,
                         sha256=sha(dst),aggregate_received=self.received)
        return dst

    def raw_file(self,name,raw):
        self.diag_bytes+=len(raw)
        check(self.diag_bytes<=RAW_DIAG,"raw diagnostic storage cap")
        p=self.root/name
        with p.open("xb",buffering=0) as f:
            check(f.write(raw)==len(raw),"short diagnostic write")
            os.fsync(f.fileno())
        check(p.stat().st_size==len(raw) and sha(p)==hashlib.sha256(raw).hexdigest(),"diagnostic integrity")
        return {"bytes":len(raw),"sha256":sha(p)}

    def crypto(self,phase,args,out_cap=16384):
        # Existing trusted host GPG tools only; never run any received program.
        p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        bufs={p.stdout:bytearray(),p.stderr:bytearray()}
        limits={p.stdout:out_cap,p.stderr:16384}; live=list(bufs); fail=None
        try:
            while live:
                ready,_,_=select.select(live,[],[],self.left())
                check(ready,"crypto output deadline")
                for pipe in ready:
                    data=os.read(pipe.fileno(),min(8192,limits[pipe]+1-len(bufs[pipe])))
                    if not data: live.remove(pipe); continue
                    bufs[pipe].extend(data)
                    check(len(bufs[pipe])<=limits[pipe],"crypto output cap")
            rc=p.wait(timeout=self.left())
        except Exception as e:
            fail=str(e)[:512]
            if p.poll() is None: p.kill()
            rc=p.wait()
        finally:
            out=bytes(bufs[p.stdout]); err=bytes(bufs[p.stderr])
            p.stdout.close();p.stderr.close()
        # De-armor stdout is the converted, public-only private keyring itself.
        out_name="release-key.gpg" if phase=="dearmor" else phase+".stdout"
        ob=self.raw_file(out_name,out); eb=self.raw_file(phase+".stderr",err)
        self.log("crypto",phase=phase,rc=rc,failure=fail,stdout=ob,stderr=eb)
        check(not fail and rc==0,"crypto operation failed")
        return out

    def run(self):
        key=self.fetch(KEY,"ncopa.asc",64*1024)
        armor=key.read_bytes()
        check(armor.count(b"-----BEGIN PGP PUBLIC KEY BLOCK-----")==1 and
              armor.count(b"-----END PGP PUBLIC KEY BLOCK-----")==1 and
              b"PRIVATE KEY BLOCK" not in armor, "expected one public key armor block")
        gpg=["/usr/bin/gpg","--batch","--no-options","--homedir",str(self.home),
             "--no-default-keyring","--no-auto-check-trustdb"]
        display=self.crypto("show_key",gpg+["--with-colons","--with-fingerprint","--with-subkey-fingerprint","--show-keys",str(key)])
        lines=[s.split(":") for s in display.decode("utf-8","strict").splitlines()]
        tags=[r[0] for r in lines]
        check(tags.count("pub")==1 and not any(t in ("sec","ssb") for t in tags),"one public-only primary required")
        fprs=[]; role=None
        for row in lines:
            if row[0] in ("pub","sub"): role=row[0]
            elif row[0]=="fpr" and role:
                check(len(row)>9 and re.fullmatch("[0-9A-F]{40}",row[9]),"key fingerprint structure")
                fprs.append((role,row[9]));role=None
        check([f for role,f in fprs if role=="pub"]==[FPR],"primary fingerprint mismatch")
        allowed={f for role,f in fprs}
        binary=self.crypto("dearmor",gpg+["--output","-","--dearmor",str(key)],out_cap=64*1024)
        check(bool(binary),"empty private public keyring")
        sums=self.fetch(PREFIX+BASE+".sha256",BASE+".sha256",4*1024)
        found=[line for line in sums.read_text(encoding="ascii").splitlines()
               if line.strip() and (line==BASE or (line.split(maxsplit=1)[-1].strip().lstrip("*")==BASE))]
        check(len(found)==1,"ambiguous exact basename checksum")
        match=re.fullmatch(r"([0-9a-fA-F]{64}) [ *]"+re.escape(BASE),found[0])
        check(match,"checksum row not exact")
        expected=match.group(1).lower()
        self.log("base_expected_hash",sha256=expected,primary=FPR)
        signature=self.fetch(PREFIX+BASE+".asc",BASE+".asc",4*1024)
        archive=self.fetch(PREFIX+BASE,BASE,5*1024**2,required_sha=expected)
        status=self.crypto("verify",["/usr/bin/gpgv","--homedir",str(self.home),
                                     "--keyring",str(self.root/"release-key.gpg"),"--status-fd","1",
                                     str(signature),str(archive)])
        tokens=[s.split() for s in status.decode("utf-8","replace").splitlines() if s.startswith("[GNUPG:] ")]
        valid=[t for t in tokens if t[1:2]==["VALIDSIG"]]
        check(len(valid)==1 and len(valid[0]) in (11,12),"one valid signature required")
        signer=valid[0][2]; primary=valid[0][11] if len(valid[0])>11 else signer
        check(signer in allowed and primary==FPR and
              not any(t[1:2] in (["BADSIG"],["ERRSIG"],["NO_PUBKEY"],["EXPSIG"],["EXPKEYSIG"],["REVKEYSIG"])
                      for t in tokens),"unexpected signer or status")
        self.log("END",final=True,disposition="SIGNED_BASE_TRANSPORT_ONLY",
                 received=self.received,sha256=sha(archive),signer=signer,primary=primary,
                 archive_bytes=archive.stat().st_size,expanded=False,wall_s=time.monotonic()-self.start)
        return 0


def alarm(*args):
    raise RuntimeError("internal wall deadline")


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--dest",required=True)
    dest=Path(ap.parse_args().dest); start=time.monotonic();stage=None
    signal.signal(signal.SIGALRM,alarm); signal.alarm(TIME)
    try:
        check(os.getuid()==os.geteuid()!=0 and len(os.sched_getaffinity(0))==1,"single nonroot CPU required")
        check(dest.is_absolute() and dest.parent.resolve()==dest.parent and
              Path("/home/6T_HDD") in dest.parents and 0<os.statvfs(dest.parent).f_frsize<=4096,
              "fresh private destination/allocation units")
        os.umask(0o077);dest.mkdir(mode=0o700,exist_ok=False)
        stage=Stage(dest,start)
        return stage.run()
    except Exception as e:
        if stage:
            stage.log("STOP",final=True,error=str(e)[:1024],received=stage.received,
                      wall_s=time.monotonic()-start)
        return 1
    finally:
        signal.alarm(0)
        if stage: stage.receipt.close()


if __name__=="__main__":
    sys.exit(main())
