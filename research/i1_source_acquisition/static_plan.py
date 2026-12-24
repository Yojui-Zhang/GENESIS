"""One frozen archive profile for RoboLoc-G v3 plan-only evidence.
Never extract, execute, or accept measurement files. Not a generic source guard.
"""
import hashlib
import json
import pathlib
import re
import stat
import sys
import zipfile

NAMES = {
    "GANTRY_LINUX_CNC/" + take + "_gantry.ngc"
    for take in ("circle", "zigzag1", "zigzag2", "zigzag3", "zigzag4", "random1", "random2")
}
NAMES.add("GANTRY_LINUX_CNC/still_gantry.txt")
DIRECTORY = "GANTRY_LINUX_CNC/"
EXPECTED_SIZE = 3788
EXPECTED_MD5 = "1e71d21facf7df5b15441d5bf057249e"


def report(kind, **facts):
    print(json.dumps({"kind": kind, **facts}, sort_keys=True, ensure_ascii=True), flush=True)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inspect(path):
    require(path.name == "GANTRY_LINUX_CNC.zip", "unexpected transport filename")
    with path.open("rb") as file:
        payload = file.read(8193)
        require(len(payload) == EXPECTED_SIZE, "transport size mismatch")
        require(hashlib.md5(payload).hexdigest() == EXPECTED_MD5, "transport MD5 mismatch")
        report("transport", bytes=len(payload), md5=EXPECTED_MD5,
               sha256=hashlib.sha256(payload).hexdigest())
        # Pin the exact bytes inspected (no reopen by pathname).
        import io
        with zipfile.ZipFile(io.BytesIO(payload), "r") as archive:
            entries = archive.infolist()
            require(len(entries) in (8, 9), "central count mismatch")
            found = set()
            total = 0
            for entry in entries:
                name = entry.filename
                mode = (entry.external_attr >> 16) & 0xffff
                kind = stat.S_IFMT(mode)
                report("central", name=name, original_name=entry.orig_filename,
                       bytes=entry.file_size, compressed=entry.compress_size,
                       crc32=f"{entry.CRC:08x}", mode=oct(mode),
                       method=entry.compress_type, flags=entry.flag_bits)
                require(entry.orig_filename == name and name not in found,
                        "invalid or duplicate central filename")
                found.add(name)
                require(not (entry.flag_bits & 1), "encrypted entry")
                require(entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                        "unsupported compression")
                if name == DIRECTORY:
                    require(entry.is_dir() and kind in (0, stat.S_IFDIR)
                            and entry.file_size == 0, "invalid exact directory")
                    continue
                require(name in NAMES and not entry.is_dir(), "not exact plan path")
                require(kind in (0, stat.S_IFREG) and not (entry.external_attr & 0x10),
                        "special or directory member")
                require(0 < entry.file_size <= 32768 and entry.compress_size <= len(payload),
                        "member size outside budget")
                total += entry.file_size
                require(total <= 131072, "total decoded size outside budget")
            require(found in (NAMES, NAMES | {DIRECTORY}), "missing exact take paths")
            report("central_pass", regular_files=8, directory=int(DIRECTORY in found),
                   uncompressed_bytes=total)
            # All central constraints validated. In-memory read; no extraction.
            # ZipFile checks local name/overlap and CRC on complete bounded read.
            decoded = 0
            for name in sorted(NAMES):
                entry = archive.getinfo(name)
                with archive.open(entry, "r") as member:
                    data = member.read(32769)
                require(len(data) == entry.file_size, "member size mismatch")
                require(not any(byte < 32 and byte not in (9, 10, 13) for byte in data)
                        and 127 not in data, "binary marker/control")
                value = data.decode("utf-8", errors="strict")
                lines = value.splitlines()
                # Lexical evidence only; no command parser, controller, or execution.
                # These flags are not acknowledgments nor proof of pre-capture custody.
                report("plan_text", name=name, bytes=len(data),
                       sha256=hashlib.sha256(data).hexdigest(),
                       lines=len(lines), nonempty=sum(bool(s.strip()) for s in lines),
                       generation_label=bool(re.search(r"(?im)\b(?:date|generated|timestamp)\s*:", value)),
                       ack_word=bool(re.search(r"(?i)\b(?:accepted|acknowledged|actual_position|ack)\b", value)))
                decoded += len(data)
            require(decoded == total, "total read mismatch")
            report("complete", regular_files=8, text_bytes=decoded,
                   measurement_payloads_opened=0, controller_calls=0,
                   result="PLAN_ARTIFACTS_PRESENT_NOT_CAUSAL_SOURCE_ADMISSION")


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "exactly one path required")
        inspect(pathlib.Path(sys.argv[1]))
    except Exception as exc:
        report("stop", error_type=type(exc).__name__, reason=str(exc))
        sys.exit(2)
