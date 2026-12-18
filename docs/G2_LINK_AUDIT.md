# G2 有向格面連接審計

2026-12-19 ｜ [AL-1.0](ARCHITECTURE_LOCK.md) WP-A 部分、WP-C FAILED ｜ R02、R13、R14

## 決策

保留啟發式預設。GLE1 僅作 TEMP 對照。相同交點換用來源連接能大幅改善結果，下一步先處理折返候選與頂點流形，再評估格面結構化損失。暫停局部二分類加時訓練。

64 格點，100 件訓練、20 件開發，完整網格掃描重建。未測文字或圖片生成。每組比對全部 20 個 ID、來源 SHA-256、GXD1 SHA-256 均相同。GTX 1080 Ti，PyTorch 2.7.1+cu126，FP32，24 epochs，577 參數，16→32→1，AdamW，BCE，原生 C++ 取負 logit 作配對代價，開口代價 0。訓練集雜湊 925fee1d08b08bbb07a1a575830a9a1d58837b2f7e82cc2e2ca3bbf388c9e1a4。每次另存 checkpoint、二進位及摘要，不發布權重。

## 實測

| 模式 | 通過 /20 | 拒絕 /20 | F@5mm | 合格才計分 /20 | 無來源自交通過 /13 |
|---|---:|---:|---:|---:|---:|
| 啟發式 | 4 | 0 | .98527 | .19953 | 4 |
| GLE1 17 | 3 | 1 | .93375 | .14967 | 3 |
| GLE1 29 | 4 | 1 | .93404 | .19953 | 4 |
| GLE1 43 | 4 | 2 | .88588 | .19953 | 4 |
| 來源連接，診斷用 | 15 | 5 | .74161 | .74161 | 13 |

拒絕計零。通過要求成功返回、零自交對、零非流形頂點及分量數與來源一致。分量數相同仍可能缺件。來源連接可繞過配對候選限制，不代表可達上界。先前僅排除方向矛盾的三個種子均通過 4 件，拒絕 1、2、2 件。修正後訓練對從 1,364,264 降至 1,338,663，資料分布改變，不能用 BCE 下降宣稱改善。

無來源自交的 13 件各組均零拒絕，原始 F@5mm 均超過 .989。啟發式有 8 件分量數錯誤、3 件非流形。修正後三種子分量錯誤降至 3、4、3 件，非流形增至 10、9、9 件，兩類可重疊。未達 12/20 與 11/13。鎖區、跨端 logit 誤差、獨立確認集、動態穿模及世界提交仍 UNVERIFIED。

## 契約與不可達標籤

Python 由格邊還原格面、交點與對端 ID，與來源索引切片逐項一致。C++ 獨立核對格面總數與開口數，尚未逐項輸出 ID 比對。開口以 GXL1 的 255 表示，轉成全域對端 ID 時用 −1。座標還原以來源單位為準，網格抽取的額外位移另計。此讀取器只載入證據，不授權動態。

| 集合 | 交點 | 格面 | 開口端 | 方向衝突 | 同邊反向受阻 | 交錯 | 衝突聯集 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 訓練 | 621669 | 1196972 | 31658 | 516 | 1301 | 358 | 2145 |
| 開發 | 131211 | 254702 | 6362 | 40 | 248 | 86 | 369 |

在無來源自交子集中，11/13 件共有 74 個同邊受阻格面，方向與交錯均為零。尚無證據能把每個受阻配對認定為合法折返。下一輪以來源路徑及相鄰格面延續性標註折返、異層開口與量化歧義，加入相對雙片不可橋接反例，分開測候選召回與選擇誤差。保留硬拒絕，禁止直接解除同邊保護。

## 重現

需已準備的衣物快取與新輸出目錄。從倉儲根目錄執行。

```bash
set -e
unset PYTHONPATH
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
bash scripts/build_runtime.sh
p=.venv/bin/python
d=workspace/link-replay
$p scripts/prepare_links.py "$d/train"
$p scripts/audit_links.py "$d/train/manifest.json" "$d/train-audit"
$p scripts/probe_sheets.py "$d/base"
$p scripts/probe_sheets.py "$d/oracle" --links
$p scripts/audit_links.py "$d/oracle/scores.json" "$d/dev-audit"
for seed in 17 29 43; do
  $p scripts/train_links.py "$d/train" "$d/model$seed" --seed "$seed"
  $p scripts/probe_sheets.py "$d/run$seed" --link-model "$d/model$seed/links.bin"
done
bash scripts/test_cuda.sh
```
