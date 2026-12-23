# I1-S01 engineering freeze（只人工驗、0 新真資料）

接續 [S01 prereg](I1_S01.md) `82f4b9f` + `119a02f`。實作凍結候選供兩獨立末審；**這份文件不授權真 train/test**。來源資格依原 `de95bb9`；在此實作及等量人工驗證全程未讀任何新的原 DGLTPS XLSX，亦未用兩已資格 low 真資料擬合。仍只原來源前置讀過2個 low 檔；其餘2train＋5test未開。人工 benchmark 是機械／數學／位元和時間資源驗證，沒有一項其 MAE 或梯度結果是科學證據，不據此挑超參/模型。保留原題所有失敗停止規則，main 不改。

## 實作及硬 pin

| 受控檔 | SHA-256 |
|---|---|
| `scripts/s01_pressure_study.py` | `010ba812aaed6060394086f5040aedf0f10123aa8994ec63bc33470c23d7e43e` |
| `tests/i1_s01_predictor.cpp` | `30f31d008dd5526c7ac9c90ea5bb4d75dbc2ca73c169cb0263aefc4b17f2aac5` |
| `tests/test_i1_s01_pressure.py` | `241231e71980fafd5e468bf1807e9f949bc73fe32a70e908030bd7d997d20eb3` |
| 單次人工／正式共用 native binary | `32561e600472b252a81f75b71cc140be246454c2929cb590a1d0127fd3c777f8` |

Python3.12.2 + NumPy2.1.3 binary64 / g++ C++17 `-O2 -ffp-contract=off -Wall -Wextra`。訓練與模型輸出唯一實現；native 推理是另一獨立算式／逐項 double，host 保有查核 scope 但不給 actor 真 source 路徑，實 policy 只有 `B`+固定32984B父靜態包，回ACK1；每 run 新程序，兩筆 warmup raw u/y 各33B，後續 P1B→完整46 double 368B→raw分卷寫完+flush成功→才給當列33B 的強制 pipe時序。這是受託邊界，不是惡意同UID沙箱或斷電 fsync 保證。結尾不再傳未見步；native 硬拒先到第三row、重覆 predict、非法 range/magic，無跨run資料或更新。每 run parent boot 32985B/ACK1B另帳，真 evidence wire 記錄 `R`+32B、`P`+368B；父 blob 本身另外封存，raw按1MiB分卷、研究 PID/時間獨立。所有23 predictor 同一頻率、同一雙頭結果，沒有以較少輸出或錯資料弱化某臂。

- `train`/`test` CLI 兩明確階段。split SHA常數與官方所有原 ZIP SHA、中央目錄、CRC/大小、phase exact allowlist，前後核原件；開成員前先 write/flush `source-open`，XLSX safe read-only XML，拒公式/外連、真缺欄/時間排序/非有限/越界；只忽略無值 style尾列。僅外 ZIP 直接子ZIP bytes hash，不解碼未許 XLSX。N依真資料≤2048；合法最後一筆保留。所有4 train 的投影、row bytes、epoch sequence hashes、aux真置換、init/final C-order binary64、51成熟 fits（各4λ×4 LORO+一次全4run）及原 G/C/均值、LORO 與λ、全 per-batch summary 和抽定批 snapshots 留在新相位 output。
- 梯度 summary 136B little-endian (`<HBBHHIHH15d`): seed, arm index, epoch 0-based, batch 0-based, B, 1-based real optimizer step, common nonzero coord count, 0 reserved；15 double依序 raw gas/water trunk L2、raw dot（S0無共同維度記0）、effective gas/water trunk L2、merged/拼接 actual grad L2、true trunk update L2、remove-gas/remove-water 之同 pre-Adam counterfactual θ差 L2（未寫入真父）、兩 head gradient L2、兩 head 真 update L2、兩 head half-MSE。完整 sampled batch 檔頭 `<4I>`=B/trunk每頭實數尺寸/兩反事實各向量尺寸/step，接 B 個 int32 index，接 x(B×8), d(B×2), pre θ,m,v, 真 grad222, raw per-head(2×trunk), used per-head(2×trunk), 去 gas/water 結果 vector, post θ,m,v（其餘全 little-endian double）。取 epoch 0/49/99 第一／最後 batch，一次實在當時計，不事後擬造。
- 每已完成 arm `state` 4×222 doubles 依序 init/final/m/v，順序依3seed×6臂；每 row 實 train joint/full label均等出現100次，不將 train N不同當等run權重。每 S 的90% true gradient and counterfactual actual update門及 head真訓門，任一失敗留階段原件不補訓；D blocked contribution和去 blocked head 差恆0，S0真獨立 trunk，不把 two-head B/M 或錯配當真監督。強成熟 solver不刻意減容量或使用test選λ。Neural 每arm wall另存、閉式 family 記51 fit原量及係數/數值；全prep計時含所有訓練、gradient counterfactual audit額外算術、fit及I/O。Native 一次推理整比較包的時間含真IPC/監護；各 method MAC/參數按已知結構分帳，**不當已量出單臂獨立 latency/實際能耗**。
- 凍結 parent magic `S01LP001` 8B + 18×222 double（31,968B）＋ VARX18、NARX90、R1 18 double（1,008B）=32,984B。PERSIST/SECANT無權重。`test` 先核 parent SHA、真 train-only receipt SHA、script/native SHA、四訓 exact成員及父所屬phase；父不通不開test或native。真訓後雙獨立父門及主控顯式另准，不能因人工合約GO自動打開真train/test。

## 唯一人工全規模驗證與完整原件

全部人工由 `tests/test_i1_s01_pressure.py` 固定 fixture seed/formula產生九個單sheet假 XLSX（每1201列、400 style 空尾、兩數值路可查），使用完全獨立人工源目錄、人工 split/hash；不接真 source 常數路徑。先不相交 parser（包括 shared/inline header、真有值0、不合法中空、公式、外部 rel、錯欄/時序/非有限/越界、unsafe path）、strict-past window及permutation、全222參數逐一有限差分+Adam/兩真梯度去頭、R1 whitening之不同 Cholesky/輸出特徵解、群非劣反例、真pipe未封/提早/父錯誤/同合法歷史不同未來的輸出對照，全部人工合約exit0 (0.24s, maxRSS38,528KiB)。另外純 scope 負控改人工切分和兩個錯 parent/receipt SHA，確拒於任何資料打開之前、無actor (0.13s, 33,468KiB)。後者只增加測試檔／負控，未改同一真實作或二進位，無再次人工訓練。

| 人工等名義尺寸程序（各一次） | 真分母／工程證據 | `time -v` 壁時 / maxRSS | Phase文件數量/bytes（manifest自身外延按實際） |
|---|---|---|---|
| train | 4×1201人工真行/4,796 windows；18個模型各7500=135,000 arm optimizer 真step；每頭各模型479600 label-use；135,000×136=18,360,000B 梯度原摘要；108定點實batch snapshots；三 S 各7500/7500共同有效且兩head實update各7500；51完整成熟fit；32984B父 | 45.61s / 49,856KiB, exit0, 120s cap | output全部22,114,419B含 manifest |
| test | 5×1201行、5995 origins、23×2輸出275,770實scalar預測；5不同真child PID，各同boot+row/tick protocol；每run送73,817B與收441,233B (含boot/ACK)，全不含boot監護raw2,410,320B；5 run逐拍 native 對向量獨立算式最大1.5543122344752192e−15bar（門1e−11） | .64s / 41,548KiB, exit0, 60s cap | output全部2,792,687B含 manifest |

實程序單 CPU `taskset -c 1`、BLAS/OMP 各1，`ulimit -v 524288 -f 1024` (KiB AS/檔)；time maxRSS 是最大程序，不宣稱全樹/全機。clipped/unknown不混分母、全原料 IO included；每階段總 output≤64MiB、最大單檔1,020,000B，固定100 epochs未縮。人工fit benchmark代表名義尺寸非真data科學成績或最大N實測。原件保留 `/tmp/genesis-s01-engineering-LatWQAFg` 及逐 SHA驗的gitignored永久 `runs/private-world-receipts/s01-engineering-LatWQAFg` (0700目錄/0600檔，binary700)，**250件26,277,643B**（不含最終清冊），SHA `f34e5c2296a410f5a91ddcdff2c25b1b51a670396698170b5d9e98180acaa26c`。人工 parent SHA `40aa3bcc21ef893d1ead6dcd919f9fd03d73db6125d0fe1e13fa76684efbc39e` **不可用於真data**；人工train receipt `b74338e0909b8764bbcb63d8a378085a382507621bf465ef558d71893f81b215`，人工test `eba29ae9961572c02a2e2cea6286f044f8574a93259b56f26b9a62ebeaff577e`。不推原始人工權重／私人grade。

## 待另明示准入的真程序命令（現在禁止啟動）

1. 先核本凍版、source split/原件、actor/script pin、清潔研究分支，建立私新空 parent 目錄的上層 (例如 `T=$(mktemp -d /tmp/genesis-s01-formal-XXXXXXXX); chmod 700 "$T"`)。只使用上述已封 native binary，不重編換hash。下列每次新 `--out` 不得已存在，wall time／外層 stdout/stderr獨立保留；`--binary-sha` 不准由未知任意檔自動取值。真train唯一一次：

```bash
BIN="$PWD/runs/private-world-receipts/s01-engineering-LatWQAFg/actor"
BSHA=32561e600472b252a81f75b71cc140be246454c2929cb590a1d0127fd3c777f8
(ulimit -v 524288 -f 1024; taskset -c 1 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \
  /usr/bin/time -v -o "$T/train.time" timeout 120s python3 -B scripts/s01_pressure_study.py train --binary "$BIN" --binary-sha "$BSHA" --out "$T/train" > "$T/train.out" 2> "$T/train.err")
```

2. 完整訓父門獨立查：四真成員/shape/SHA、真x/d及源次序、每seed/每步全部grad摘要與采樣確值、同init、true detach/mismatch、各90%門與 Adam 更新、51成熟fits全λ/loro與最終正規方程及 rank1 真數值、全18神經父、receipt/parent SHA與資源。**現在未有真 parent 或真 receipt 的 SHA**，不能使用人工者。任一步失敗保存並HOLD；不重試。只有雙審父門加主控明示同一真父 SHA及真train receipt SHA才准真test。

3. 真test唯一主，前項雙門後用 `$PSHA`/`$RSHA` 由主控批准的真值，不能取人工父或自行換 SHA；所有工程硬門與兩正式報/完整原件重播一致；若真主工程失敗 replay 禁止；若工程完整成功，唯一同版同父 replay（科學失敗也只許這個證確定性 replay）。各自新 `OUT`=`$T/main` / `$T/replay`，time/log 各另名：

```bash
(ulimit -v 524288 -f 1024; taskset -c 1 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \
  /usr/bin/time -v -o "$OUT.time" timeout 60s python3 -B scripts/s01_pressure_study.py test --binary "$BIN" --binary-sha "$BSHA" --parent-dir "$T/train" --parent-sha "$PSHA" --receipt-sha "$RSHA" --out "$OUT" > "$OUT.out" 2> "$OUT.err")
```

保留每 phase原 failed/完整 raw、所有兩頭/3seed/嚴格過去全來源負控；主程式任何錯誤直接停止，不改 fixture實驗以救真結果，不剪 metrics，不自行授權新資料。**截至此凍結只完成工程准入，真資料額外開0、真train0、真heldout0；兩審末版與root批准尚待。**
