"""Only explicit fixed corrupt copies of genuine saved checkpoint; never modify legal original."""
from pathlib import Path
root=Path('originals'); source=root/'state/A.fm17'; data=source.read_bytes(); assert len(data)>64
for d in ('truncated','corrupted','wrongid'):(root/d).mkdir()
(root/'truncated/A.fm17').write_bytes(data[:-1])
bad=bytearray(data);bad[len(data)//2]^=1
(root/'corrupted/A.fm17').write_bytes(bad)
(root/'wrongid/B.fm17').write_bytes(data)
