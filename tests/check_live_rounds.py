"""Independent byte-for-byte check of the two live P1 positive transcripts."""
import json
from pathlib import Path
import struct
import sys

seen = set()
for name, ticks in (("split", range(11, 40, 14)), ("long", range(1, 120, 2))):
    boot, close = json.loads((Path(sys.argv[1]) / (name + ".json")).read_bytes())
    assert boot["kind"] == "probe_boot" and boot["output_hex"] == "52"
    assert close["kind"] == "probe_close" and close["exit"] == 0
    assert boot["session"] == close["session"] == name
    assert boot["probe_pid"] == close["probe_pid"] > 0
    assert boot["supervisor_pid"] == close["supervisor_pid"] != close["probe_pid"]
    sent = bytes.fromhex(close["input_hex"])
    received = bytes.fromhex(close["output_hex"])
    assert len(sent) == close["input_bytes"] == 45 * len(ticks)
    assert len(received) == close["output_bytes"] == 1 + 46 * len(ticks)
    expected = bytearray(b"R")
    for i, tick in enumerate(ticks):
        frame = struct.pack(">cBhHHH", b"D", 1, 121, tick, tick + 1, tick + 1)
        row = sent[45*i:45*(i+1)]
        query, fence = row[11:27], row[28:44]
        for token in (query, fence):
            assert token not in seen
            seen.add(token)
        choice = bytes([1 - i % 2])
        assert row == frame + b"Q" + query + b"F" + fence + choice
        expected.extend(frame + b"A" + query + choice + b"K" + fence + choice)
    assert received == expected
    print(name, close["probe_pid"], len(sent), len(received))
assert len(seen) == 126
