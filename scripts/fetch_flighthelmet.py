"""Verify and cache a single CC0 Khronos multi-atlas source. No model execution."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

from scripts.r1b.data import publish

REV = "6927e3f720516e33929f0361d564a2c075f4b3d2"
BASE = f"https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/{REV}/Models/FlightHelmet"
CARD = "7724b64fb4fae1135ddec3738d1eb9320d3bb9c890f599c423a09e205fb7257f"
DOC = "c9c16c8b85749f62f38ec6069700e5388c6894d8e566f51a35cc270255402cd3"


def fetch(url, limit):
    return subprocess.run(["curl", "-fsSL", "--proto", "=https", "--max-filesize", str(limit),
                           "--max-time", "60", "--retry", "2", url],
                          stdout=subprocess.PIPE, check=True, timeout=185).stdout


def acquire(out):
    pins = json.loads(Path("configs/flighthelmet.json").read_bytes())
    if len(pins) != 17 or sum(p["size"] for p in pins.values()) > (64 << 20):
        raise ValueError("source budget")
    out.mkdir()
    with TemporaryDirectory(dir=out) as folder:
        stage = Path(folder)
        card = fetch(BASE+"/README.md", 65536)
        if hashlib.sha256(card).hexdigest() != CARD or b"publicdomain/zero/1.0" not in card:
            raise ValueError("license card")
        (stage/"README.md").write_bytes(card)

        def get(name):
            n, oid = pins[name]["size"], pins[name]["blob"]
            if not re.fullmatch(r"FlightHelmet(?:\.(?:bin|gltf)|_Materials_[a-zA-Z]+_[a-zA-Z]+\.png)", name):
                raise ValueError("untrusted path")
            if not 0 < n <= 8 << 20:
                raise ValueError("file budget")
            data = fetch(BASE+"/glTF/"+name, n)
            sha = hashlib.sha256(data).hexdigest()
            if (len(data) != n or sha != pins[name]["sha256"]
                    or hashlib.sha1(f"blob {n}\0".encode()+data).hexdigest() != oid):
                raise ValueError("source mismatch")
            if name.endswith(".png"):
                if data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
                    raise ValueError("PNG header")
                if not all(0 < x <= 4096 for x in struct.unpack(">II", data[16:24])):
                    raise ValueError("image dimensions")
            (stage/name).write_bytes(data)
            return name, sha

        with ThreadPoolExecutor(3) as pool:
            files = dict(pool.map(get, pins))
        if files["FlightHelmet.gltf"] != DOC:
            raise ValueError("description mismatch")
        doc = json.loads((stage/"FlightHelmet.gltf").read_bytes())
        if {e["uri"] for e in doc["images"]+doc["buffers"]} != set(pins)-{"FlightHelmet.gltf"}:
            raise ValueError("unverified reference")
        publish(stage/"sources.json", dict(base=BASE, license="CC0-1.0", card=CARD, files=files))
        stage.rename(out/"verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    acquire(parser.parse_args().out)
