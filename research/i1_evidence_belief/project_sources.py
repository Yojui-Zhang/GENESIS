"""Static NC15 source preservation, no actor execution or expected claims."""
import hashlib
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PINS = (
    ("AL12", "docs/ARCHITECTURE_LOCK.md", "85942a6b5da4277f279688750b3c57ec00accc86", "c06f1a607037a27363c9356763783883297432c6", "8171f9d001eba376de9dd29fc6919411c5c82721b1f78019912607fec92928f6", 22949),
    ("AL13", "docs/ARCHITECTURE_LOCK.md", "5e5b5ce5a9ae1b7d5716578bbb256d53c4206320", "36fa1b894abccc3dea55cef6bd6af392341d764e", "7ae151fa90f28b9b64c30a5b3e84d34132075f08335fbad8321bc6ad06b675c3", 29862),
    ("AL13C", "docs/ARCHITECTURE_LOCK.md", "a1583544cc963d719d1c5c9cf467efc3ef05c8b7", "c8195c73084c9ae2509f10c44ee80375a057b5a6", "5eca76393d887cd99313cf0193c4f0d3be80c0155b1e2cac8350d96c3cc73b2f", 38183),
    ("AL14", "docs/ARCHITECTURE_LOCK.md", "84bdae1c01d192e359b5934386b651e1001d9bbe", "724ded5fb25d997d5715f7dd21f6294b0e9f19b5", "b71b2e4f6da7758fb931d7586154b64c57c6afa39dab4a0be3add00621c5259d", 40129),
    ("PLAN14", "PROJECT_PLAN.md", "84bdae1c01d192e359b5934386b651e1001d9bbe", "bf1f5d0ea96dc417add1b29e7bd12e2c0b2483ac", "28331df7f7c6a3ab370068d51eb5a0afdf31f76077df4f99953ab2a6349c6ecb", 8311),
)

def git(*args):
    return subprocess.check_output(["git", "-C", str(HERE), *args])

def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: project_sources.py EXISTING_EMPTY_DIRECTORY")
    out = Path(sys.argv[1])
    if not out.is_dir() or out.is_symlink() or any(out.iterdir()):
        raise SystemExit("dedicated existing empty directory required")
    for a,b in zip(PINS[:3], PINS[1:4]):
        subprocess.check_call(["git","-C",str(HERE),"merge-base","--is-ancestor",a[2],b[2]])
    # Verify all identity/byte pins before writing any original.
    payloads = []
    for ident,path,rev,blob,sha,n in PINS:
        row = git("ls-tree", "--full-tree", "-l", rev, path).decode().rstrip("\n")
        meta, name = row.split("\t", 1)
        mode, kind, obj, size = meta.split()
        assert name == path and mode == "100644" and kind == "blob" and obj == blob and int(size) == n
        raw = git("cat-file", "blob", blob)
        assert len(raw) == n and hashlib.sha256(raw).hexdigest() == sha
        raw.decode("utf-8")
        payloads.append((ident,raw))
    assert sum(len(raw) for _,raw in payloads) <= 8*1024*1024
    for ident,raw in payloads:
        with (out/(ident+".md")).open("xb") as f:
            f.write(raw)
    print(f"Preserved {len(payloads)} pinned originals; Ancestry checks 3/3; bytes={sum(len(x) for _,x in payloads)}")

if __name__=="__main__":
    main()
