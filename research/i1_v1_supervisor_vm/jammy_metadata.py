"""VM01-T02: exactly eight signed metadata objects, no package or image retrieval."""
import argparse
import datetime as dt
import email.utils
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time
import urllib.request

CAP = 19 * 1024**2
RAW_DIAGNOSTICS = 512 * 1024
RECEIPTS = 128 * 1024
EXPANDED = 128 * 1024**2
KEYRING = Path("/usr/share/keyrings/ubuntu-archive-keyring.gpg")
KEY_SHA = "1a4dd63e5c76728960a2edddae22e2e0fc53df8e8b87806deb971030ac704eb0"
ARCHIVE_KEYS = {"790BC7277767219C42C86F933B4FE6ACC0B21F32",
                "F6ECB3762474EDA9D21B7022871920D1991BC93C"}
CD_KEYS = {"843938DF228D22F7B3742BC0D94AA3F0EFE21092"}
SUITES = (("archive.ubuntu.com", "jammy"), ("archive.ubuntu.com", "jammy-updates"),
          ("security.ubuntu.com", "jammy-security"))
TARGET = {"qemu-system-x86", "qemu-system-common", "qemu-system-data", "qemu-utils"}
BASE = "https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release/"
MIN_VERSION = "1:6.2+dfsg-2ubuntu6.30"


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Study:
    def __init__(self, dest, started):
        self.root, self.started = dest, started
        self.received = self.expanded = self.receipt_size = 0
        self.report = (dest / "receipt.jsonl").open("xb", buffering=0)
        self.diagnostic_bytes = 0
        self.lists = dest / "lists"; self.lists.mkdir()
        self.gpg_home = dest / "gpg"; self.gpg_home.mkdir()
        self.packages = {}

    def left(self):
        t = 115 - (time.monotonic() - self.started)
        require(t > 0, "whole-stage wall deadline")
        return t

    def log(self, event, final=False, **kwargs):
        raw = (json.dumps({"event": event, **kwargs}, sort_keys=True) + "\n").encode()
        require(self.receipt_size + len(raw) <= RECEIPTS - (0 if final else 4096), "receipt cap")
        require(self.report.write(raw) == len(raw), "short receipt write")
        os.fsync(self.report.fileno()); self.receipt_size += len(raw)

    def fetch(self, url, dst, maximum, expected=None, expected_sha=None):
        self.log("start_object", url=url, cap=maximum, expected_bytes=expected)
        body = 0
        req = urllib.request.Request(url, headers={"Connection": "close", "Accept-Encoding": "identity",
                                                  "User-Agent": "GENESIS-VM01-T02"})
        opener = urllib.request.build_opener(NoRedirect())
        with dst.open("xb", buffering=0) as f:
            try:
                with opener.open(req, timeout=min(15.0, self.left())) as r:
                    require(r.status == 200 and r.geturl() == url, "nonexact HTTP response")
                    cl = r.headers.get_all("Content-Length")
                    require(cl and len(cl) == 1 and re.fullmatch(r"[0-9]{1,10}", cl[0]) and
                            not r.headers.get_all("Transfer-Encoding") and
                            r.headers.get("Content-Encoding", "identity").lower() == "identity",
                            "nonexact HTTP framing")
                    length = int(cl[0])
                    require(0 < length <= maximum and self.received + length <= CAP and
                            (expected is None or length == expected), "declared size bound")
                    while body < length:
                        self.left()
                        data = r.read(min(65536, length-body))
                        require(data, "short HTTP body")
                        body += len(data); self.received += len(data)
                        require(f.write(data) == len(data), "short stored write")
                    require(r.read(1) == b"", "unexpected HTTP body tail")
                os.fsync(f.fileno())
                require(dst.stat().st_size == body == length, "persisted size discrepancy")
                if expected_sha:
                    require(digest(dst) == expected_sha, "persisted signed SHA256 mismatch")
            finally:
                os.fsync(f.fileno())
                self.log("object_receipt", name=dst.name, body_received=body,
                         persisted=dst.stat().st_size, sha256=digest(dst), aggregate=self.received)

    def diagnostic(self, name, raw):
        require(self.diagnostic_bytes + len(raw) <= RAW_DIAGNOSTICS, "raw diagnostic cap")
        self.diagnostic_bytes += len(raw)
        p = self.root / name
        with p.open("xb", buffering=0) as out:
            require(out.write(raw)==len(raw), "short diagnostic write")
            os.fsync(out.fileno())
        require(p.stat().st_size==len(raw) and digest(p)==hashlib.sha256(raw).hexdigest(),
                "diagnostic integrity")
        return {"bytes":len(raw), "sha256":digest(p)}

    def verify(self, args, allowed, cleartext=False):
        # Read only gpgv's authenticated cleartext. Preserve both original
        # status/diagnostic channels (cleartext itself is in the signed original).
        options = ["--status-fd", "2", "--output", "-"] if cleartext else ["--status-fd", "1"]
        cmd = ["/usr/bin/gpgv", "--homedir", str(self.gpg_home),
               "--keyring", str(KEYRING), *options, *map(str, args)]
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        streams = {proc.stdout: bytearray(), proc.stderr: bytearray()}
        limits = {proc.stdout: 512*1024 if cleartext else 64*1024, proc.stderr: 64*1024}
        active = list(streams)
        failure = None
        try:
            while active:
                ready, _, _ = select.select(active, [], [], self.left())
                require(ready, "signature deadline")
                for pipe in ready:
                    buf = streams[pipe]
                    data = os.read(pipe.fileno(), min(8192, limits[pipe]+1-len(buf)))
                    if not data:
                        active.remove(pipe); continue
                    buf.extend(data)
                    require(len(buf)<=limits[pipe], "signature output cap")
            rc = proc.wait(timeout=self.left())
        except Exception as e:
            failure = str(e)[:512]
            if proc.poll() is None: proc.kill()
            rc = proc.wait()
        finally:
            stdout = bytes(streams[proc.stdout]); stderr = bytes(streams[proc.stderr])
            proc.stdout.close(); proc.stderr.close()
        prefix = args[0].name
        raw_err = self.diagnostic(prefix+".gpgv.stderr", stderr)
        if not cleartext:
            raw_out = self.diagnostic(prefix+".gpgv.stdout", stdout)
        else:
            raw_out = {"bytes":len(stdout), "sha256":hashlib.sha256(stdout).hexdigest(),
                       "derived_from_signed_original":True}
        status = (stderr if cleartext else stdout).decode("utf-8", "replace")
        valid = {t.split()[2] for t in status.splitlines()
                 if t.startswith("[GNUPG:] VALIDSIG ") and len(t.split()) >= 3}
        self.log("gpgv", files=[Path(x).name for x in args], exit=rc, signers=sorted(valid),
                 stdout=raw_out, stderr=raw_err, failed=failure)
        require(not failure and rc==0 and valid and valid <= allowed, "invalid/unexpected signature")
        if cleartext:
            require(0 < len(stdout) <= 512*1024, "verified cleartext length")
            return stdout.decode("utf-8", "strict").splitlines()

    def release(self, host, suite):
        stem = f"{host}_ubuntu_dists_{suite}_"
        f = self.lists / (stem + "InRelease")
        self.fetch(f"https://{host}/ubuntu/dists/{suite}/InRelease", f, 512*1024)
        clear = self.verify([f], ARCHIVE_KEYS, cleartext=True)
        fields = {}
        for s in clear:
            if not s.startswith(" ") and ": " in s:
                k, value = s.split(": ", 1)
                require(k not in fields, "duplicate Release field")
                fields[k] = value
        require(fields.get("Origin") == "Ubuntu" and fields.get("Suite") == suite and
                fields.get("Codename") == "jammy" and fields.get("Acquire-By-Hash") == "yes" and
                "main" in fields.get("Components", "").split() and
                "amd64" in fields.get("Architectures", "").split(), "Release identity/by-hash mismatch")
        date = email.utils.parsedate_to_datetime(fields["Date"])
        now = dt.datetime.now(dt.timezone.utc)
        require(dt.datetime(2022,4,1,tzinfo=dt.timezone.utc) <= date <= now+dt.timedelta(minutes=5),
                "Release signed date invalid")
        if suite != "jammy":
            require(now-date <= dt.timedelta(days=7), "stale update/security Release")
        if "Valid-Until" in fields:
            require(now <= email.utils.parsedate_to_datetime(fields["Valid-Until"]), "expired Release")
        require(clear.count("SHA256:")==1, "ambiguous signed SHA256 section")
        sha = clear.index("SHA256:") + 1
        matches = []
        for line in clear[sha:]:
            if not line.startswith(" "): break
            row = line.split()
            if len(row) == 3 and row[2] == "main/binary-amd64/Packages.xz": matches.append(row)
        require(len(matches) == 1 and re.fullmatch("[0-9a-f]{64}", matches[0][0]) and
                re.fullmatch("[0-9]+", matches[0][1]), "missing/ambiguous signed index row")
        h, n, _ = matches[0]; n = int(n)
        self.log("release", suite=suite, date=fields["Date"], valid_until=fields.get("Valid-Until"),
                 index_bytes=n, index_sha=h)
        return (f"https://{host}/ubuntu/dists/{suite}/main/binary-amd64/by-hash/SHA256/{h}",
                self.lists / (stem + "main_binary-amd64_Packages.xz"), n, h, suite)

    def read_index(self, path, suite):
        relevant = ("Package", "Version", "Architecture", "Size", "Installed-Size", "SHA256",
                    "Filename", "Depends", "Pre-Depends", "Source")
        record = {}; previous = None
        with lzma.open(path, "rb") as stream:
            while True:
                self.left()
                remain = EXPANDED - self.expanded
                require(remain > 0, "expanded metadata cap")
                line = stream.readline(min(1024**2, remain))
                self.expanded += len(line)
                require(self.expanded < EXPANDED and (not line or line.endswith(b"\n")), "expanded/line cap")
                if not line or not line.strip():
                    if record:
                        k = tuple(record.get(v) for v in ("Package", "Version", "Architecture"))
                        require(all(k), "missing identity in Package record")
                        old = self.packages.get(k)
                        if old:
                            require(all(old[0].get(x)==record.get(x) for x in ("Size", "SHA256", "Filename", "Installed-Size", "Source", "Depends", "Pre-Depends")),
                                    "conflicting same-version signed records")
                            old[1].append(suite)
                        else: self.packages[k] = (record, [suite])
                    record = {}; previous = None
                    if not line: break
                    continue
                text = line.decode("utf-8", "strict").rstrip("\n")
                if text.startswith((" ", "\t")):
                    if previous in relevant: record[previous] += " " + text.strip()
                    continue
                previous, sep, value = text.partition(":")
                require(sep == ":" and (not value or value.startswith(" ")), "malformed package field")
                value = value.lstrip(" ")
                if previous in relevant:
                    require(previous not in record, "duplicate package field")
                    record[previous] = value
        self.log("index_parsed", name=path.name, expanded_total=self.expanded)

    def compare(self, a, operator, b):
        p = subprocess.run(["/usr/bin/dpkg", "--compare-versions", a, operator, b], timeout=self.left())
        require(p.returncode in (0,1), "Debian version comparison failed")
        return p.returncode == 0

    def candidate(self):
        best = {}
        for (name, version, arch), (row, suites) in self.packages.items():
            if name in TARGET and arch == ("all" if name=="qemu-system-data" else "amd64"):
                if name not in best or self.compare(version, "gt", best[name][0]["Version"]):
                    best[name] = row, suites
        require(set(best) == TARGET, "incomplete QEMU metadata")
        version = best["qemu-system-x86"][0]["Version"]
        require(self.compare(version, "ge", MIN_VERSION) and
                all(v[0]["Version"] == version and v[0].get("Source", "").split(" ")[0]=="qemu"
                    for v in best.values()) and
                "jammy-security" in best["qemu-system-x86"][1], "unfixed/mismatched/nonsecurity version")
        for row, suites in best.values():
            require(re.fullmatch(r"[0-9a-f]{64}", row.get("SHA256", "")) and
                    re.fullmatch(r"[1-9][0-9]*", row.get("Size", "")) and
                    re.fullmatch(r"[1-9][0-9]*", row.get("Installed-Size", "")) and
                    re.fullmatch(r"pool/main/q/qemu/[^/]+\.deb", row.get("Filename", "")) and
                    row["Source"] in ("qemu", f"qemu ({version})"), "QEMU signed tuple shape")
        self.log("qemu_metadata", version=version, records=best,
                 compressed_target_total=sum(int(v[0]["Size"]) for v in best.values()),
                 installed_target_KiB=sum(int(v[0]["Installed-Size"]) for v in best.values()))
        return version

    def run(self):
        plans = [self.release(*s) for s in SUITES]
        require(all(0 < p[2] <= 8*1024**2 for p in plans) and
                self.received+sum(p[2] for p in plans)+24*1024 <= CAP, "signed aggregate size bound")
        for url, dst, n, h, suite in plans:
            self.fetch(url, dst, 8*1024**2, n, h)
            self.read_index(dst, suite)
        sums = self.root / "SHA256SUMS"; sig = self.root / "SHA256SUMS.gpg"
        self.fetch(BASE+"SHA256SUMS", sums, 16*1024)
        self.fetch(BASE+"SHA256SUMS.gpg", sig, 8*1024)
        self.verify([sig,sums], CD_KEYS)
        fname = "ubuntu-base-22.04.5-base-amd64.tar.gz"
        base = [line.split(maxsplit=1) for line in sums.read_text().splitlines()
                if line.split(maxsplit=1) and
                (line.strip() == fname or (len(line.split(maxsplit=1))==2 and
                 line.split(maxsplit=1)[1].strip().lstrip("*")==fname))]
        require(len(base)==1 and len(base[0])==2 and re.fullmatch(r"[0-9a-f]{64}",base[0][0]),
                "missing/ambiguous/invalid exact Base checksum")
        self.log("base_metadata", sha256=base[0][0], binary_downloaded=False)
        version = self.candidate()
        self.log("END", final=True, disposition="METADATA_CANDIDATE_ONLY", closure="UNKNOWN_NOT_RUN",
                 qemu_version=version, wall_s=time.monotonic()-self.started,
                 received=self.received, expanded_stream=self.expanded,
                 raw_diagnostic_bytes=self.diagnostic_bytes)
        return 0


def alarm(_signum, _frame):
    raise RuntimeError("whole-stage wall deadline")


def main():
    a=argparse.ArgumentParser(description=__doc__); a.add_argument("--dest",required=True)
    dest=Path(a.parse_args().dest); start=time.monotonic(); study=None
    signal.signal(signal.SIGALRM,alarm); signal.alarm(115)
    try:
        require(os.getuid()==os.geteuid()!=0 and len(os.sched_getaffinity(0))==1,"single nonroot CPU")
        require(digest(KEYRING)==KEY_SHA,"archive keyring identity mismatch")
        require(dest.is_absolute() and dest.parent.resolve()==dest.parent and
                Path("/home/6T_HDD") in dest.parents,"fresh private volume path")
        require(0 < os.statvfs(dest.parent).f_frsize <= 4096,
                "unexpected destination allocation unit")
        os.umask(0o077); dest.mkdir(mode=0o700,exist_ok=False)
        study=Study(dest,start)
        return study.run()
    except Exception as e:
        if study:
            study.log("STOP",final=True,error=str(e)[:1024],received=study.received,
                      expanded_stream=study.expanded,wall_s=time.monotonic()-start)
        return 1
    finally:
        signal.alarm(0)
        if study: study.report.close()


if __name__=="__main__":
    sys.exit(main())
