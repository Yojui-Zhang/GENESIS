# 工況重疊能否冒充新組合測試？

[主控事前設計 7e5610f](https://github.com/Yojui-Zhang/GENESIS/commit/7e5610f) 的來源變更記錄見[來源](SOURCES.md)。官方 ZIP 只收到 3546512 bytes 的不完整檔，未解包。以下為公開副本的探索性統計，未核對原件，未讀任何感測值、擬合模型或開啟主評。

2205 列涵蓋冷卻器、閥、泵、蓄壓器全部 3×4×3×4 = 144 種設定。固定另外三項後可比較全部水準的群數依序為 48、36、48、36。只看穩定列也有全部組合。這不能證明批次獨立、控制變因充分或存在可學訊號。

|種子|逐列留出（其中穩定）|開發集同工況|按組留出（其中穩定）|開發集同工況|
|---|---:|---:|---:|---:|
|1224|416（283）|416|315（290）|0|
|1225|433（276）|433|414（200）|0|
|1226|448（303）|448|618（379）|0|

三次逐列留出皆無未見組合。按組留出全為各值已見的未見組合。兩者外推至新水準均為零。穩定列只分層統計，開發集不變。不同種子可能重複抽中同列，不合併當獨立試驗。

**裁決**　逐列只可檢查已見設定重複。未見組合先按完整工況分組，另須按設備、批次及連續歷史隔離，若兩種隔離衝突則報不可估。各組等權及最差組另報，不以列數代替獨立樣本。連續適應須另設保序試驗。本文不能估計隨機切分使分數膨脹多少，也不能回答策略因果效益。

## 重現

對來源所列副本執行 `python3 audit.py profile.txt`，預期 SHA-256 為 `867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a`。末七欄依序為按組、種子、只計穩定、留出列、同組、新組合、新水準。

```python
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

data = Path(sys.argv[1]).read_bytes()
print(sha256(data).hexdigest())
rows = [tuple(map(int, r.split())) for r in data.splitlines()]
levels = [{3,20,100}, {73,80,90,100}, {0,1,2}, {90,100,115,130}, {0,1}]
if len(rows) != 2205 or any(len(r) != 5 for r in rows) or list(map(set, zip(*rows))) != levels:
    raise ValueError("unexpected profile")
keys = [r[:4] for r in rows]
for stable in (False, True):
    unique = {k for k, r in zip(keys, rows) if not stable or r[4] == 0}
    full = []
    for i in range(4):
        counts = Counter(k[:i]+k[i+1:] for k in unique)
        full.append(sum(c == len(levels[i]) for c in counts.values()))
    print("stable only", stable, len(unique), full)
for grouped in (False, True):
    for seed in (1224,1225,1226):
        test = set()
        for i,k in enumerate(keys):
            token = ','.join(map(str,k)) if grouped else str(i)
            if int(sha256(f'{seed}|{token}'.encode()).hexdigest(),16) % 5 == 0:
                test.add(i)
        train = {k for i,k in enumerate(keys) if i not in test}
        seen = list(map(set, zip(*train)))
        for stable in (False, True):
            sample = [keys[i] for i in test if not stable or rows[i][4] == 0]
            same = sum(k in train for k in sample)
            known = sum(all(v in s for v,s in zip(k,seen)) for k in sample)
            print(grouped, seed, stable, len(sample), same, known-same, len(sample)-known)
```
