# 服裝版型與垂墜訓練資料

2026-12-18，W1/W2，G1/G2/G4，R07/R14。父基線 MAB-1.1，依 [W1–W3 實驗協議](P0_WEARABLES_PROTOCOL.md) 使用第一批標準體型。供離線研究、校準和訓練，無須在部署時存取資料站。

## 來源

- Maria Korosteleva、Timur Levent Kesdogan、Fabian Kemper、Stephan Wenninger、Jasmin Koller、Yuhan Zhang、Mario Botsch、Olga Sorkine-Hornung，*GarmentCodeData: A Dataset of 3D Made-to-Measure Garments With Sewing Patterns*，ECCV 2024。[專案](https://igl.ethz.ch/projects/GarmentCodeData/)及 [ETH Zurich v2 資料](https://doi.org/10.3929/ethz-b-000690432)。
- K. S. Ernest (iFire) Lee [Parquet 重封裝](https://huggingface.co/datasets/chibifire/datasource-garmentcodedata-v2-parquet/tree/4c24cf90b078d260f41a874e13bf7096477ba2c3)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。來源版本、原始碼外資料檔大小與 Git blob 或 SHA-256 摘要見 [版本鎖](../configs/garments.lock.json)。本專案調整座標與單位、合併 UV 重複頂點、提取幾何和標籤，日後衍生圖樣或網格須保留署名與變更紀錄。

## 重建

```bash
.venv/bin/python -m pip install -e '.[garments,geometry,test]'
.venv/bin/python scripts/fetch_garments.py
.venv/bin/python scripts/prepare_garments.py
.venv/bin/python -m pytest -q tests/test_garment_input.py
```

接著製作三張正交觀測圖和獨立窄帶距離監督，訓練圖像到服裝形狀的模型。

```bash
bash scripts/build_runtime.sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
.venv/bin/python scripts/wear_samples.py --workers 5
.venv/bin/python scripts/train_wear.py workspace/p3/field17 --epochs 72 --batch 8
.venv/bin/python -m pytest -q tests/test_wear_maps.py
```

中斷後用相同參數加 `--resume` 載入 last.pt。訓練從 train 取三張 160² 前景亮度影像，從 val 的場誤差選 best.pt，匯出 wear.onnx。單面和無陰影消融另列。正面朝 −Y，右側從 +X 觀測，背面從 +Y，背景零，取景邊長 1.92 m，中心 (0,0,0.86)。目標是 160×80×160 格的截斷無符號距離，每格 12 mm，2.5 格外截斷。這是布面位置的近似，暫無實測布料厚度。沒有從測試影像調權重。訓練 37 件、驗證 2 件有部分頂點超出設定空間，保留在分母內。

幾何標籤以 C++ 逐三角形距離算出，與 libigl 獨立核對。只取影像和同時製作監督的兩條路必須輸出完全相同的影像。另以 4 件、CPU、兩輪的微型訓練核對中途恢復和一次完成的 ONNX 位元組相同。後者只驗證續訓機制。

下載檔案存在時核對雜湊，部分檔案可續傳，轉換目錄須為新路徑。預設來源為 `workspace/p3/garments`，轉換後位於 `workspace/p3/drapes`。封存的批次共 3,123,915,966 bytes，沒有下載其餘批次。來源 sim_mesh 單位為公分、參照體型單位為公尺。統一轉成公尺，原 (X,Y,Z) 轉 (X,−Z,Y)，朝向 −Y，Z 向上。幾何資料只有 v、f。捨棄的 UV 可從原始 PLY 重新取得。身體僅作碰撞與尺寸參照。

| 官方分割 | 上衣 | 褲裝 | 裙裝 | 洋裝 | 連身褲 | 合計 | 原始紀錄中身體／自碰撞數皆為零 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 訓練 | 677 | 220 | 663 | 908 | 147 | 2615 | 1415 |
| 驗證 | 46 | 13 | 45 | 56 | 13 | 173 | 100 |
| 測試 | 52 | 17 | 41 | 52 | 3 | 165 | 101 |

3,450 件模擬網格中 497 件不在官方分割，記入 rejected，2,953 件完成轉換，分割內無缺失或重複頂點集合。以來源、面數、方向、尺度、有限值和雜湊檢查。實測索引 SHA-256 為 `a954dbb1a6215982c1787f8d38df8ff0ef47769cc818df60a4e5bbf6ba11d311`。三項資料測試通過。模擬器原始碰撞紀錄和 GENESIS 幾何檢驗的定義不同，不能據此認定任何服裝都安全。這批資料不涵蓋所有體型、姿勢與材料，沒有真實穿搭語言、飾品或動作的獨立標註。

## 第二批獨立幾何驗證

2026-12-19 ｜ M1/M2 G2 R02/R07/R13/R14。批次 00 的官方驗證切分已用於 B01–B10。為後續預登記實驗保留同版本 [批次 01](https://huggingface.co/datasets/chibifire/datasource-garmentcodedata-v2-parquet/blob/4c24cf90b078d260f41a874e13bf7096477ba2c3/default_body/batch-01.parquet) 的完整官方驗證切分。它不替換 B10 的確認組，亦不證明跨資料集泛化。[擴充版本鎖](../configs/garments.extra.lock.json) 綁定原版設定檔摘要，沿用上方作者、CC BY 4.0、官方切分與座標轉換。原版下載命令不會額外下載新批次。

```bash
unset PYTHONPATH
.venv/bin/python scripts/fetch_garments.py --batch 1
.venv/bin/python scripts/prepare_garments.py --batch 1 --validation-only
bash scripts/test.sh tests/test_garment_input.py
```

驗證過整份 Parquet（3,083,941,044 bytes）及批次附檔，依官方 ID 在匯入 PLY 前過濾。只建立 173 件驗證網格及標準體型，分別有上衣 56、裙 48、洋裝 46、褲裝 16、連身褲 7。缺失或略過任何驗證樣本即中止，保留既有目錄。輸出 `workspace/p3/drapes-b01-val/index.json` 的 SHA-256 為 `6dd113560dd41a9e91a3a1bb584cddb1b92ec299cfeabf3db3c5b57677410ed8`。與批次 00 的 2,788 件 train / val 逐檔核對，ID、PLY 摘要、NPZ 摘要與排序後的精確公尺頂點集合均無重複。未確認版型家族獨立。兩批官方 test 均未用於此次評估。

## 文字、輪廓與參照體型

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
.venv/bin/python scripts/train_wear_flow.py workspace/p3/outline17
.venv/bin/python scripts/train_wear_text.py workspace/p3/text17
.venv/bin/python scripts/prepare_clearance.py workspace/p3/body-fit2
.venv/bin/python scripts/export_outfit.py workspace/p3/v1 --field workspace/p3/field17/best.pt --outline workspace/p3/outline17/best.pt --text workspace/p3/text17/best.pt
.venv/bin/python scripts/verify_drape.py workspace/p3/v1
.venv/bin/python scripts/score_wear.py workspace/p3/v1/deploy workspace/p3/dev2 --per-class 4 --variant ridge0 ridge1 ridge2 ridge4 ridge8 --original-contacts
```

文字模型使用 50,000 筆合成句，獨立生成 2,048 筆同分布驗證句。輪廓模型僅從訓練影像估計投影基底，用類別與款式條件學習連續流。圖像到窄帶距離訓練 72 輪、輪廓 450 輪、文字 22 輪，先依三者各自驗證損失選第 68、401、12 輪。匯出後 4 張 ONNX 圖合計 3,414,073 個可訓練參數，另有投影基底與常數，推理不查詢訓練集。此處未測廣域自由語言。

原體型 23,752 個頂點有 111 對自交面。合併重合頂點會額外產生一個非流形頂點。因此保留原始索引，對相交面頂點逐次執行最多 0.25 mm 鄰域修正，預設總位移上限 2 mm，超標拒絕。共 129 點改動，6 次後 CGAL 無自交，最大 1.500 mm，全體平均 0.00177 mm。保留原始及修正參照的摘要，原始體型只作第二個表面交集核對。舊的工作目錄 collider 不適用。

單件診斷命令如下，輸出需為新目錄。加 --strict 遇到穿透或無法驗證即不提交。沒有 --collider 只檢查生成物自身。--sheet 為正、右、背三張等寬正方形橫排 PNG。亦可用 --front，或 --front、--side、--back 三張同尺寸 PNG。背景透明或四個角落同色。預覽圖須同一體型與取景。

```bash
build/runtime/bin/genesis-drape workspace/p3/v1/deploy --parse '穿著藍色長袖洋裝，配金色腰帶，不戴帽子'
build/runtime/bin/genesis-drape workspace/p3/v1/deploy workspace/p3/one --prompt '藍色短袖洋裝' --collider workspace/p3/body-fit2 --fit --strict
build/runtime/bin/genesis-drape workspace/p3/v1/deploy workspace/p3/two --sheet workspace/p3/one/input.png --collider workspace/p3/body-fit2 --fit --strict
```

原生對照測試的最大絕對差，輪廓 1.97e−6、生成距離分數 3.40e−6、直接看圖 1.52e−6。分圖和橫排輸入的 OBJ 雜湊相同。另測過錯誤類別、缺圖、預算、摘要破損和拒絕後無輸出。20 件開發組只用於選擇提案，正式結果另列。

### IDEA-W04 距離場峰值精修（G2/R02/W1）

原始等值面厚度大，細小凸起也會落在取樣點之間。舊版參照場的 20 件驗證服裝有 1 件連帽服碰到耳朵。新版在身體頂點、邊中點和面重心量測三線性內插高估量，每個格點扣除相鄰見證的最大高估值。共調整 32,669 點，最大 5.411 mm。這只對取樣處提供保守修正，輸出仍檢查實際三角形。重建請使用新路徑 body-fit2。

假設沿局部一致的反法線逐步往預測峰值移動，可以在保留拓撲的條件下減少殼厚偏差。固定 iso 0.6、間距與擴張各 2 mm、六輪平滑、每輪上限 0.34 個格距，若翻面、碰撞、退化或平均預測值未改善即縮步或回退。每一方向 8,192 個面積取樣點，距離對側三角面，F 值由雙向覆蓋率算調和平均。以下為每類前四件驗證設計，[逐件結果](results_wearables/ridge.json) 不代表全體表現。

| 預算 | 平均接受輪數 | 雙向平均 mm | F@10mm | 無向法線角度 | 穿透、自交或原始體型面交集件數 |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 7.980 | .554 | 18.76° | 0 |
| 1 | 1 | 6.440 | .745 | 18.69° | 0 |
| 2 | 1.85 | 5.876 | .807 | 18.69° | 0 |
| 4 | 2.70 | 5.651 | .825 | 18.70° | 0 |
| 8 | 2.85 | 5.641 | .825 | 18.70° | 0 |

第 8 輪邊際幫助小。全域縮步可能被少數折角限制，後續對照局部約束。法線精度仍不足，固定拓撲不能藉此修復缺失部件。

### 局部限速、折角保護及曲率正則化

在同一批 20 件上，步長限制為局部反向面距離扣 1 mm 後的 38%，逐面要求有向投影面積至少保留 25%，不合格頂點額外縮步。這是候選提案中的近似保護，不提供最小厚度保證。每次接受前仍要全網格檢查。命令沿用上例，分別指定新的輸出目錄與下列變體。

| 變體 | 說明 | 雙向平均 mm | F@5mm | F@10mm | 無向法線 |
|---|---|---:|---:|---:|---:|
| [local1](results_wearables/local.json) | 局部 1 輪 | 6.280 | .437 | .780 | 18.71° |
| local2 | 局部 2 輪 | 5.214 | .511 | .865 | 18.67° |
| local4 | 局部 4 輪 | 4.319 | .664 | .902 | 18.84° |
| local8 | 局部 8 輪 | 3.850 | .740 | .917 | 19.12° |
| [fair8_20](results_wearables/fair.json) | 正則化 0.20 | 3.799 | .746 | .916 | 18.73° |
| fair8_40 | 正則化 0.40 | 3.769 | .746 | .915 | 18.53° |
| fair8_65 | 正則化 0.65 | 3.722 | .751 | .915 | 18.47° |
| fair4_40 | 正則化 0.40，4 輪 | 4.251 | .679 | .902 | 18.45° |

八組都 20/20 通過此靜態檢查，皆完成各自預算。採 fair8_65 作主測，以 0.15 個百分點 F@10 的開發組差距換取較低的平均距離及法線角度，另報延遲。原生命令加 `--fit --collider workspace/p3/body-fit2 --iso .6 --gap-mm 2 --push-mm 2 --smooth 6 --refine 8 --local --regularize .65 --strict`。正式協議見 [W05](P0_WEARABLES_PROTOCOL.md)。

## ADR-W08　距離標籤按批次解壓

G2、R12–15。資料已按樣本獨立壓縮及雜湊，直接用 `--workers 4` 依取樣順序讀取，每次重查 SHA-256。記憶體保留索引、標籤和打散順序，解壓的場只隨批次與解析度成長。若擴到多磁碟讀取受限，對照分片或順序預取，同資料次序和精度下不得改變結果。

GTX 1080 Ti，seed 17、160²、2615/173 件、`--epochs 72 --batch 8 --stop-after 1`。比較 [原訓練器](https://github.com/Yojui-Zhang/GENESIS/blob/c475bb9/scripts/train_wear.py) 與按批讀取。PyTorch 峰值 allocated 7,356,133,888 → 1,430,633,472 bytes，GNU time 最高 RSS 6,183,476 → 1,455,708 KiB。含啟動首輪 39.94 → 30.19 秒，含舊流程的一次預載成本。兩次以 `torch.equal` 比較所有模型與 AdamW 張量、亂數、順序與驗證值均一致，場誤差 0.2117774784564972。此對照只改讀取方式。

### 續訓、顯存不足與低記憶體選項

`--batch 8` 是一次更新累積的件數。`--micro-batch 4` 每次前向取四件，尾批按實際件數加權。預設每 100 步、每輪與指定暫停點原子保存 `last.pt`。只載入自己產生的檔案。

```bash
run=workspace/p4/field-new
.venv/bin/python scripts/train_wear.py "$run" --save-every 100 --stop-after-steps 193
.venv/bin/python scripts/train_wear.py "$run" --save-every 100 --resume
```

* 使用同一資料、模型、批次、裝置類型、精度、重算設定與總輪數。保存當輪打散表、進度、損失累計、CPU/CUDA 亂數、縮批紀錄、模型、優化器與 AMP 狀態，依進度重建學習率。若需要，續訓可顯式降低 micro-batch，BatchNorm 和增強樣本會隨之改變。前向或反向 OOM 時丟棄部分梯度、還原亂數和 BatchNorm，再縮批重試同組索引。優化器更新期間失敗或單件也超限則停止，請由乾淨的 `last.pt` 恢復。此能力限此訓練器。
* 可選 `--checkpoint-blocks`，用 [PyTorch 非重入式重算](https://docs.pytorch.org/docs/2.7/checkpoint.html) 並隔離統計量。預設 FP32。`--precision fp16` 使用 GradScaler，非有限梯度時降 scale 重試。`--precision bf16` 需原生支援，本機明確拒絕。31 件短跑不能判斷混合精度品質。
* 舊版與串流版三輪完全相同。新增保護後於 193/981 步中斷再續訓，結束的模型、AdamW、亂數及驗證結果仍相同。以 `torch.cuda.set_per_process_memory_fraction` 限單程序配置器 1,060 MiB，31 件、2 輪真實 OOM 將 8 降至 4，結果與固定 4 一致。固定 4 加重算亦一致，峰值 774,860,800 → 495,906,816 bytes。強制中止、磁碟失敗與恢復契約見 [測試](../tests/test_wear_training.py)。

* 三輪取訓練器計時，舊版整批預載 83.83 秒，只有串流 75.55 秒，加入逐步失敗回復、有限值檢查與存檔後 102.72 秒（含一次重啟，分段累計），再加入一批主機預取的連續跑為 94.11 秒。最後一版峰值 1,430,690,304 bytes。四組末輪指標及狀態張量相同。各一趟的時間含 I/O 波動，不把資源改善當成品質增益。

## W05　官方測試切分

按 [c3f9179 預先登記](https://github.com/Yojui-Zhang/GENESIS/blob/c3f9179/docs/P0_WEARABLES_PROTOCOL.md) 執行。[全 165 件、13 種配置、配對差與逐件結果](results_wearables/heldout.json) 保留 2 件裁切樣本。中斷後採同一凍結執行檔完整重跑，前 97 件的狀態與三位小數 F 日誌相同，未依結果重選。重現時在評測命令使用 `--binary workspace/p3/locked/fair/bin/genesis-drape` 或核對相同摘要的建置。

| 輸入與精修 | 兩項檢查及有效體積 | 平均 mm ↓ | F@5mm ↑ | F@10mm ↑ | 法線 ° ↓ | 平均秒 |
|---|---:|---:|---:|---:|---:|---:|
| 投影外殼及貼合 | 143/165 | 17.299 | .342 | .502 | 29.69 | .55 |
| 三面灰模，0 輪 | 165/165 | 8.827 | .374 | .548 | 19.73 | .76 |
| 三面灰模，1 輪 | 165/165 | 7.149 | .426 | .771 | 19.43 | 1.11 |
| 三面灰模，2 輪 | 165/165 | 6.110 | .495 | .852 | 19.28 | 1.42 |
| 三面灰模，4 輪 | 165/165 | 5.128 | .672 | .890 | 19.25 | 2.11 |
| 三面灰模，8 輪 | 165/165 | 4.648 | .732 | .901 | 19.30 | 4.29 |
| 單面灰模，8 輪 | 164/165 | 5.100 | .711 | .880 | 19.48 | 4.30 |
| 三面平塗，8 輪 | 158/165 | 5.061 | .701 | .875 | 19.67 | 4.24 |

主方案相對 0 輪的平均距離差 −4.179 mm，配對 95% 區間 [−4.338, −4.018]。F@10 差 +.353，區間 [+.341, +.364]。165 件都接受至少兩次更新，距離與 F@10 全數改善。法線僅 125 件改善，4 輪平均角度略優於 8 輪。8 輪各件 P95 距離的平均為 14.946 mm，面積比 .869，類別判對 153 件。CPU 四路並行時單程序峰值最高 147,112 KiB。按檢查失敗計零，單面與平塗 F@10 各為 .877、.852。

**適用範圍**只涵蓋校準正交視圖、已知單一體型、靜態模擬服裝。通過原生檢查與 CGAL 原表面交集檢查，仍可能遺漏窄褶、薄邊和內層細節。換體型、自由照片、姿態變換、配件及商用模型需另測。此切分已開封，後續調參不能沿用為獨立驗收。
