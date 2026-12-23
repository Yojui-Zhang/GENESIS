# N · D2 公開工程 READY（非確認通過）
共同 BASE `9ebb52cb2aa366b89a66b884840f30bcc1f3bbe0`；短支線 `r14/native`；預登記 `655cce150fea33c9590b11ab68824f3fa90ad9e3`（後續僅去除三處空行空白）。**執行工具凍結 `57654a1b15db6681958dee9696a790a1d96289ce`。** 未推遠端，未動 main、預設核心或世界；所有結論限原機 CPU。對應 Q 公開練習 `f87ba5e508c9bc35677dacb18ba51f89651788b0`，無私題、金標或 L 結果。所有 R14 正式確認與晉級仍未驗。

## 檢核
- **44/44 單元、23/23 原生公開控制通過。** 加入七個舊幾何/拒絕測試檔的一次相關回歸為 70/70（包含這 44 個，不能相加）。完整全庫、跨主機、GPU 未測。原機 ORT 1.20.1 CPU、GCC 9.4、CMake 3.16.3；binary、converter 與 9 個模型檔的 manifest 鎖見 [FROZEN](FROZEN.json)。
- [逐列工況](results.jsonl)：**33 個位置 = 19 PASS + 1 FAIL + 1 UNVERIFIED + 12 NO_CALL**，21 次實際生成、0 未執行。包含公開 Q 四個 create 語句 × 三種子 = 12/12 合格（僅兩種參數，翻譯與重播非獨立樣本）；四個非建立語句 × 三種子 = 12/12 不呼叫。原始請求與轉接三種子共六件全部合格，三對的請求位元、網格摘要與獨立功能量測全同。過大銷在合法輸入域內因間隙衝突判 FAIL；僅一次接觸預算判 UNVERIFIED，均無可用網格。另測篡改公開 mesh 摘要被拒。
- **R12 反例沒有消失。** south、種子 29、銷半徑 1.26 的新生成 C 通過本輪取樣壁厚與投影淨空，但相對 A 的體積差 **7.2935568%**，仍超過 R12 的 5% 保形門。新網格與封存 C 同摘要；所測為同族、定向與離散層/角，不保證連續壁厚、未見族或真實物性。單獨執行 R13 在原 A 得 KEEP，未計為新建。
- 第一輪生成 1 次並通過獨立量測，對照在第一個 seed 遇到 `0`／`0.0` 與 `1`／`1.0` 序列化不一致，停止；保留 [原失敗及兩摘要](first_failure.json)。只調整原生轉接後有單位欄位的浮點序列化，不改整數輸入/拒絕條件，新增負零及不同型別測試後，以新目錄從頭重跑公開控制。未在確認資料開發，沒有確認重試。
- 成本：首次負例 8.63 s、526832 KiB；新套件 41.86 s、529476 KiB、約 7.57 MB 主要結果、21 次生成，另 1 次唯讀 KEEP。工程共 22/60 次實際生成（兩輪），均為 2 CPU、0 GPU；初始原生重建 8.70 s、321024 KiB；70 項相關回歸 3.77 s、561432 KiB，舊套件另驗預生成拒絕及唯讀修復，不是新增模型實驗。總量未達 512 MiB、30 分鐘、4 GiB 上限。[各控制與成本](engineering_checks.jsonl)。

## 可重播入口
從工作樹根執行（Q 備有對應分支和公開檔），舊 SDK、唯讀模型、原機工具鏈及專案 Python 環境需已存在。build/ 與 workspace/ 不入庫；其他工具鏈要另外登記，不能繞過凍結摘要。N 不讀任何私題，本工具可由 Q 以隔離程序使用。

```bash
bash scripts/r14_n_build.sh
common=$(realpath "$(git rev-parse --git-common-dir)")
py=$(dirname "$common")/.venv/bin/python
mkdir -p workspace/r14-n
w=$(mktemp -d workspace/r14-n/public-XXXXXXXX)
git show f87ba5e508c9bc35677dacb18ba51f89651788b0:docs/R14/Q/practice.gold.jsonl > "$w/public.jsonl"
(ulimit -v 4194304; export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 GENESIS_ORT_THREADS=2 GENESIS_SHARED_BYTES=65536; "$py" -B scripts/r14_n_controls.py --public-practice "$w/public.jsonl" --out "$w/controls")
# 單一 seed：INPUT 為調用者提供的計畫（不是提示或答案目錄），NEW 事前不存在、父目錄已建。
"$py" -B scripts/r14_n_run.py --plans "$INPUT" --seed 17 --out "$NEW"
"$py" -B scripts/r14_n_run.py --plans "$INPUT" --seed 17 --out "$NEW" --verify
```

第一個指令建立 `receipts.jsonl` 和 `run.json`，第二個唯讀重轉每筆輸入、比對檔與凍結程式碼摘要、重算獨立量測，**不再次生成**。報告內時間為原結果，非核算新耗時。另可釘選 `run.json` 及 `receipts.jsonl` 外部摘要作批次提交見證。每個有效建立以 `row-NNN/request.json`、`exit.json`、`native/report.json`、實際產物取證；非建立不得有此目錄。不接受輸入列中的路徑、種子、額外欄位或直接設定接觸預算。輸入斷言失敗、錯摘要或獨立量測與 native PASS 不合，停止後續建立；不准將未測改稱通過。餘下的 96 個結構化正例位置、L 端到端及所有整合門由 Q/主控依既定規約執行；同一張成績表不可直接填入本包公開通過率。
