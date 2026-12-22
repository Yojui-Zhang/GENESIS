"""Local failure/retry integration check. No account, CLI or network requests."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

worker = runpy.run_path(str(Path(__file__).with_name("genesis-worker")))
original_run = subprocess.run
attempts = []


def fake_author(cmd, **kwargs):
    if cmd[0] == "/usr/bin/bwrap":
        return original_run(cmd, **kwargs)
    assert Path(cmd[0]).name == "agy" and len(attempts) < 2
    if attempts:
        assert "1 failed" in cmd[-1]
    attempts.append(cmd[-1])
    code = ("@@ impl.py\nnumber = %d\n@@ END\n" % len(attempts) +
            "@@ test_impl.py\nfrom impl import number\ndef test_value():\n    assert number == 2\n@@ END")
    return subprocess.CompletedProcess(cmd, 0, json.dumps(dict(response=code)).encode())


if __name__ == "__main__":
    from io import StringIO
    with patch.object(sys, "argv", ["genesis-worker", "impl.py", "test_impl.py"]), \
            patch.object(sys, "stdin", StringIO("local retry check")), \
            patch.object(subprocess, "run", fake_author):
        worker["main"]()
    assert len(attempts) == 2
    print("offline retry verified")
