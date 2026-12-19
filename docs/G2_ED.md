# G2 E＋D 首輪 · 表徵解析度

依 [AL-1.1 §8](ARCHITECTURE_LOCK.md)，本輪為 R 軌開發診斷。目標為定位已知形狀的損失，保留 G2、W1–3 及發布限制。

## 事前固定

- E0 以 0244ba7 [Studio](STUDIO.md) 的 check-bxJ6rYRh 七筆紀錄及兩條種子 17 生成為基準，凍結輸入、權重、執行檔、產物與 B41 摘要。新目錄重播，初始人偶、轉頭、換色及環形網格須逐位元一致，拒絕與未知仍須各自成立。事件 ID 及計時可變。
- E1 以既有 Household form_data 全部 36 件 val 正規化網格，沿 manifest 順序，禁用 test/unseen。對每件同一批 float32 三角形使用原生 genesis-crossings encode --directed，固定 64 格對照 32、128 格。單 CPU 工作序列，108 次，每次原生限 60 秒，整輪量測上限 15 分鐘、輸出預算 2 GiB。無訓練、無模型替換。編解碼為確定性處理，雙向各取 8192 點、取樣種子 123，八個固定離軸視角。Studio 依原順序檢視，禁止只留最佳案例。
- Q 報輪廓 IoU、雙向表面距離及分量與 Euler 同時相符數，D 報 F@0.25%、F@0.5%（分母為參考最長邊）、法線角。S 依現有 mesh_metrics 靜態封閉、方向、面積、體積、CGAL 自交與非流形檢查。拒絕、無效、未知分開且品質得分計零，距離與角度只比共同有效對。保留每件 payload、耗時、峰值 RSS。靜態檢查不授予世界提交資格，動態、間距及功能未測。
- 128 格相對 64 格需全分母平均 F@0.25% 嚴格改善、原有效與拓撲相符各零流失、無新增未知才保留為細節參考。另報原相符集逐件品質退步。任何流失保留 64 對照並歸因，禁止全域升級。僅改取樣密度，無法據此推論等成本增益或神經生成泛化。

## E0–E1 結果

```bash
bash scripts/test_studio.sh --e0
timeout 900 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python scripts/study_ed.py workspace/ed/repeat
bash scripts/studio.sh --study workspace/ed/e1/scores.json
```

第二行為重測，需新目錄。第三行直接讀本機交付結果，亦可從 Studio 的「E1 重建對照」選 scores.json。選物件後切換格數可保留同一相機，線框和旋轉操作沿用 Studio。可追加 `--capture 新目錄` 擷取首件三種格數。所有來源與衍生網格僅留本機。

E0 以 configs/studio_e0.sha256 核對 50 份基準檔，隔離 Xvfb 重播 check-9L5rY81Z 七筆操作符合預期，保留三個版本。E1 的 workspace/ed/e1/scores.json 摘要為 `22c2e25f6adb7857004e36a68547cc064e81f5203b7576e8a711cfcd42f2020c`。108 份網格及對應交點檔逐一重驗摘要，108 份靜態有效，無拒絕、無效或未知。每列分母 36。

| 格數 | 分量及 Euler 皆符 | F@0.25% | F@0.5% | 輪廓 IoU | 平均法線角 | 平均交點檔 KiB | 原生平均牆鐘 ms | 原生峰值 KiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 32 | 12 | .7696 | .8658 | .9049 | 14.26° | 24.8 | 34.7 | 13220 |
| 64 | 17 | .9276 | .9784 | .9711 | 7.32° | 104.6 | 81.8 | 20464 |
| 128 | 22 | .9940 | .9997 | .9911 | 3.91° | 427.4 | 284.5 | 50096 |

128 格新增 6 件相符，流失 1 件。原相符組 F@0.25% 無退步。00997 圓墩在 64 格為一件、Euler 2，128 格多出獨立 16 面小片，總 Euler 4。小片面積佔比約 5.09×10⁻⁸，輪廓 IoU .9991 仍漏判。32 格也有 16 面小片但位置不同。成因未定位，保留原網格與負例，不刪小件。兩項拓撲摘要相符仍不足以證明結構等價。**128 未過零流失條件，保留 64 對照**。原生耗時不含離線評分。已知資料重建無法代表開放生成。

## E2a 事前固定 · 生成造型與精修分離

固定 E0 物件模型、20 步 Heun、CPU 兩執行緒、512 三視圖、strict。文字依序為 `round ring with a central hole`、`solid sphere`、`tall vertical cylinder`、`flat horizontal disk`，種子 17/29/43，每個條件配對零次與最多八次精修。24 次，每次限 30 秒，總計 5 分鐘、256 MiB，禁重試挑樣。僅量測最低形狀必要條件。必須靜態通過、單一封閉正向分量，環 Euler 0，其他 Euler 2。球最長軸 / 最短軸 ≤1.2，柱高 / 最大水平跨度 ≥1.5，盤高 / 最大水平跨度 ≤0.5。拒絕及未知計零。若八次相對零次命中數沒有提高或有原命中流失，不宣稱精修改善全域造型。記錄同種子不同提示的網格摘要、實際接受輪數、失敗及成本。禁止把必要條件當作完整語意命中或 G2 驗收。

## E2a 結果與決策

`timeout 300 .venv/bin/python scripts/study_shape.py workspace/ed/shape-repeat` 可用新目錄重測。交付結果 workspace/ed/e2a/scores.json 的 SHA-256 為 `c5e16c57c0daeee312a527cef6a84bace1584bd3300a60e993002a809386bd2d`。已逐一核對 24 筆 report.json 與 mesh.obj 摘要。每件保留三視圖，例如 workspace/ed/e2a/sphere-17-8/view_0000.png。相同文字、種子與精修預算可由 Studio 獨立物件模式重現。

| 文字 | 零次命中 | 最多八次命中 | 各種子實際接受次數 | 精修後觀察 |
|---|---:|---:|---|---|
| round ring with a central hole | 0/3 | 3/3 | 3、3、3 | 單分量，Euler 0，種子 17 與 Studio 原網格一致 |
| solid sphere | 0/3 | 0/3 | 3、3、3 | 軸比約 1.63，三份網格摘要相同 |
| tall vertical cylinder | 0/3 | 0/3 | 3、3、3 | Z 高與水平跨度比約 1.206，三份網格摘要相同 |
| flat horizontal disk | 0/3 | 0/3 | 3、4、6 | 高寬比 0.796–0.816 |

24 次皆通過原生靜態檢查，拒絕、未知皆 0。平均執行時間從 219.1 增至 257.3 ms。12 組中 3 組改善、0 組流失，僅能支持環形任務的必要條件改善。零次時每個提示均有三個不同網格摘要。精修後球與柱各自變成一個摘要，不能單憑摘要判斷其他物件的視覺多樣性。

下一個受控問題為 E2b。native/runtime/inference.cpp 的 conditions.onnx 從文字產生 coarse、fine、critic，第一輪往 coarse 移動，往後在窄帶靠近 fine。先固定相同輸入，分離第一輪、窄帶更新與候選選擇，定位比例偏差及種子差異消失的時點。此為待驗假設。禁止依四題名稱新增手工生成模板。未更換預設、未投入長訓或宣告正式升級。

回歸執行 `bash scripts/test.sh tests/test_study_ed.py tests/test_directed_native.py tests/test_outfit_rig.py tests/test_contact_native.py`，68 passed。Studio 首件高腳椅三檔畫面保留於 workspace/ed/screens/，破壞副本網格摘要時視窗拒絕顯示，未產生截圖。E0 沙箱首次 X11 連線失敗，隔離 Xvfb 重試成功。

## E2b 事前固定 · 定位種子收斂與比例誤差

沿 E2a 四提示、種子 17/29/43、同部署與 strict，僅開發診斷。獨立編譯原生探針，不替換 Studio 使用的二進位。每組重跑原演算法 0、1、2、3、8 輪上限，比較首輪、窄帶、終點。0、8 輪 OBJ 必須與 E2a 全部逐位元一致才解讀。比較每提示三個網格摘要數及三對包圍盒跨度向量平均歐氏距離，另報 Euler、單分量及原比例條件。摘要不同不等於視覺差異。保留 coarse/fine/critic 直接抽面跨度與每個候選的控制器分數、跨度及拓撲摘要。中間抽面不具提交資格。

三個隔離對照各 12 組，沿用最多八次更新預算。A 略過首輪 coarse，只做七次窄帶；B 保留首輪，窄帶更新量乘 0.5；C 沿用候選順序，改取第一個滿足原增益與抽面條件的候選。只修改單一因素。合計 96 次，每次兩執行緒、30 秒，全輪推理 5 分鐘、256 MiB。失敗與未知計零，成本與有效數分列。相對原 8 輪若有原命中流失、新拒絕或未知、或總命中未提高，均不得作為造型改善方案。多樣性單獨報告。三組無收益即停止此方向加碼。無訓練、無預設更動。

## E2b 結果 · 2026-12-20

```bash
# 直接查看交付結果
bash scripts/studio.sh --study workspace/ed/e2b/scores.json
# 核對網格、場、報告摘要和候選比例
.venv/bin/python scripts/audit_refinement.py workspace/ed/e2b
# 另建重測目錄，保留原本 build/runtime
cmake -S native -B build/ed -DGENESIS_RUNTIME=ON -DORT_ROOT="$PWD/workspace/onnxruntime-linux-x64-1.20.1" -DCMAKE_BUILD_TYPE=Release
cmake --build build/ed --target genesis-refine-probe genesis-run -j3
timeout 300 .venv/bin/python scripts/study_refinement.py workspace/ed/repeat-e2b
```

本機 scores.json SHA-256 為 `a1579eadf61fd7cb4b0d1cfa8f0e4ab0c670b3baae710db430b147c59199508e`。96 個輸出全數通過靜態檢查，拒絕與未知各零。E2a 兩端共 24 個 OBJ 逐位元重現。每一組採相同的 12 組文字與種子，數字為輪數上限。平均時間含探針額外抽面與渲染，僅供控制成本。所有探針產物強制 strict 並標記 diagnostic_only，不安裝、不提交世界。

| 策略 | 命中 / 12 | 球 / 柱不同 OBJ 數 | 球 / 柱平均跨度差 | 平均 ms |
|---|---:|---|---|---:|
| baseline-0 | 0 | 3 / 3 | .3210 / .3189 | 234 |
| baseline-1 | 2 | 3 / 3 | 0 / 0 | 261 |
| baseline-2 | 3 | 3 / 2 | 0 / 0 | 268 |
| baseline-3 | 3 | 1 / 1 | 0 / 0 | 272 |
| baseline-8 | 3 | 1 / 1 | 0 / 0 | 286 |
| skip-8 | 3 | 3 / 3 | .0167 / .0156 | 289 |
| half-8 | 3 | 3 / 3 | .0081 / <.0001 | 278 |
| first-8 | 3 | 3 / 3 | .0715 / .0318 | 275 |

命中全來自環形。球及柱的六次基準皆選索引 [2,1,1]，即首輪取完整的限幅 coarse 更新，接著兩次取完整窄帶更新。首輪外框尺寸一致，第三輪網格一致，但各自的 field.f32 摘要仍有三種。球與柱的目標 fine 表面比例約 1.634、1.206，盤約 .816，三者皆已偏離必要條件。coarse 與 critic 的直接抽面也偏離。這些觀測不足以區分語意編碼、資料分布或條件模型的因果貢獻。

沿 baseline-8 實際路徑逐一讀取候選（含未選及未改變，非獨立樣本）。球 36 個候選最小軸比 1.634，柱 36 個最高比 1.206，盤 48 個最低比 .588。沒有可透過原路徑重排而直接選出的比例合格候選。其他搜尋路徑仍未知。三組變體均未增加命中，依 §8 停止改精修步幅和取勝順序。保留原預設及 E0，下一個問題 E2c 為上游條件與資料覆蓋。先核對固定權重的訓練來源及比例分布、測提示改寫和方向對比，再決定是否值得重新訓練。禁止使用四個提示作特例補丁。

原生探針與正常入口分開編譯，70 項相關測試通過，E0 重播 check-fg4cno8P 通過。E1 三張、E2b 八張固定視角截圖留在 workspace/ed/e2b-e1-screens 與 workspace/ed/e2b-e2b-screens。Studio 預設顯示第一個環形案例，亦可選另外十一組。所有結果限 E2a 開發診斷，不涉及未見測試集、正式升級或新權重。

## E2c 事前固定 · 提示改寫與比例控制

核對 E0 部署、production.pt 內嵌 base/expected、兩份訓練報告及 geometry/manifest.jsonl。只讀 train 的 24³ 場，列出每類不同文字數、負值格外框高寬比範圍，另計切分筆數。以既有 text_features 計算 128 維詞與字元三連組雜湊特徵的餘弦，報最近訓練提示、原句與改寫相似度，只分析關聯。禁讀 val/test 幾何，無訓練。

沿 E2b baseline 探針、strict、E2a 四項必要條件與種子 17/29/43、Heun 20 步、零輪和最多八輪。每列依序為原句、改寫、簡述。末兩列簡述只改一詞，專測高矮控制。

| 類別 | original | rewrite | short |
|---|---|---|---|
| ring | round ring with a central hole | circular hoop with a hole in the middle | torus |
| sphere | solid sphere | perfectly round solid ball | sphere |
| column | tall vertical cylinder | upright elongated cylinder | tall cylinder |
| disk | flat horizontal disk | thin flat circular disc | flat cylinder |

共 72 次，每次 2 執行緒 30 秒，全輪 5 分鐘、256 MiB。原句 24 個 OBJ 必須重現 E2a。先報文字特徵、coarse/fine/critic 抽面，再報 0/8 輪各組必要條件命中，失敗未知計零。直接抽面只測分量、Euler 與比例，沒有靜態放行權。改寫穩定要求同類三種說法皆達標；方向比較要求同種子 tall 高寬比嚴格大於 flat，另報兩者同時達標。種子不當作獨立文字樣本。若資料內缺同類比例反差且上游目標未達標，先補配對資料與獨立驗證，禁止直接長訓、按名稱套模板或升級現有部署。

## E2c 結果 · 2026-12-20

```bash
bash scripts/studio.sh --study workspace/ed/e2c/scores.json
# 重測使用新目錄，先依 E2b 建好隔離探針，保留 E2a scores.json
timeout 300 .venv/bin/python scripts/study_conditions.py workspace/ed/repeat-e2c
```

本機報告 workspace/ed/e2c/scores.json SHA-256 為 `b58b1b28d5b94e10d8095f3d2c6b802e5f74e191f2ec9d314da31d7487c6637d`。E0 清單、部署與訓練檔摘要、內嵌權重、base/expected 兩份訓練報告、production 資料索引均追溯到 geometry/manifest.jsonl 摘要 `a9db99deaf27e33d6807bcfc020b9279a0bd16706b6aab06e9325abc3dc26639`。100 筆合成網格場切分為 60/20/20，只分析 60 個訓練場。每類 12 件，共五句。同類尺寸變化沒有對應的文字變化。

| 類別 | 唯一訓練句 | 負值格高寬比範圍 |
|---|---|---:|
| ellipsoid | smooth tall ellipsoid | 1.167–1.600 |
| torus | round ring with a central hole | .250–.286 |
| vase | hollow vase with curved body and open top | 1.333–1.600 |
| creature | four legged creature with head and tail | .824–.875 |
| double_lobe | two joined rounded lobes | .625–.750 |

此處採含兩端的負值格數，不能直接當作連續網格跨度。依 [production.py](../genesis_lite/production.py) 和 [export_native.py](../scripts/export_native.py)，mixed.jsonl 為另一個語意 adapter 的輸入。這條 v1 幾何路徑直接使用 [inference.cpp](../native/runtime/inference.cpp) 的詞及字元三連組雜湊特徵，未走該 adapter。這次結果只適用於上述 Studio 部署包。

| 固定種子 17 的環形物件 | 同一相機、最多八輪 |
|---|---|
| 原句 | 改寫 |
| ![原句](studio/e2c-original.png) | ![同義改寫](studio/e2c-rewrite.png) |

零輪 0/36，最多八輪 3/36。原句 3/12，改寫 0/12，短句 0/12。全部命中來自唯一逐字見過的環形原句。三種用詞均達標的類別與種子組合 0/12。原句 24 件全部重現 E2a，各次靜態檢查 72/72，零拒絕、零未知，逐件重驗 OBJ 與報告。零輪及最多八輪的探針平均耗時分別為 224.0 和 278.2 ms，含插樁與渲染。

- 12 個提示的 coarse 直接抽面必要條件 0/12，fine 與 critic 各 1/12，僅環形原句達標。環形同義句與原句餘弦 .507，最相近訓練句仍是原句，但三個目標的 Euler 均為 2。短句 torus 最接近橢球提示，餘弦 .160。特徵距離無法單獨解釋生成結果。
- tall cylinder 對 flat cylinder 的特徵餘弦 .600。兩種預算的方向均對 3/3，兩端同時達標均為 0/3。八輪上限時高柱 1.088–1.116、扁柱 .841–.863，fine 目標已分別只有 1.107 及 .841。此對照只測相對方向與必要比例。
- 72 項回歸通過，E0 check-PEvJnNNR 重播通過。Studio E1、E2b、E2c 固定相機輸出分別 3、8、6 張，留在 workspace/ed/e2c-*-screens。未更動模型和世界。

**決策**　現有幾何語料無法監督同類高矮控制，改寫失敗已可在上游目標觀察。資料、特徵與學習器的因果占比尚未隔離。E2d 先建立同一底形、不同高寬比與多種措辭的配對開發集，按底形與語句模板分組隔離，核對量化後的實際比例及拓撲，去重跨切分。再固定模型容量與樣本成本，比較單句與多句監督。保留 E2c 作開發回歸，另凍結新題驗證泛化。暫不長訓或換編碼器。

## E2d 事前固定 · 配對資料及等成本開發對照

只驗證同類物件的高度與中央通孔。以 seed 20261220 產生 24³ 橢圓柱截面，依固定候選順序取 15 種量化後互異的底形（旋轉 90° 及鏡像歸一，最多 500 候選）。按底形 9/3/3 切 train/val/test，每底形配高 20 格、扁 4 格，實心與通孔各一，合計 60 件。水平最長跨度限 8–12 格，通孔沿 Z 貫穿。每件以 C++ genesis-inspect 抽面、genesis-check 檢查，需靜態 PASS、單一正向封閉分量、實心 Euler 2 或通孔 Euler 0，且實測 Z 高寬比 ≥1.5 或 ≤.5。任一件失敗保留診斷並停止訓練，禁止挑樣。三個切分的底形、幾何、句型與完整句子不得洩漏。標註只涵蓋此受控幾何，無承重、布料或真實資產授權。

兩組沿用 ShapeDataset，train 同一幾何 3 筆，single 重複第一句，multi 用三句。val/test 各兩個新句型，兩組完全共用。只用 train 訓練既有 SpatialPrior（128 維原特徵、8 通道、24³），field_loss、AdamW .002、batch 6、8 epochs、種子 17/29/43 配對初始化與洗牌，固定最後一步，禁止看結果選 epoch。CPU 兩執行緒，資料與短訓各限 5 分鐘，總輸出 256 MiB。離線評測每種子 8 個不同 val 句，各自原生抽面與靜態檢查，拒絕和未知計零。主指標為拓撲與比例同時命中，另列各分項與 24 個語句幾何配對的平均佔用 IoU。每種子主指標皆改善、原命中零退步且無新增安全失敗才進下一輪確認。test 僅資料完整性，不推理。未達標退原部署，不宣稱生成器升級。

### E2d 結果 · 不升級

實作 338107a。60/60 份程序式目標通過原生靜態與造型檢查。每組 36 件訓練幾何、108 筆配對。每次 25,361 參數、144 步，六次訓練迴圈合計約 76 秒。資料及短訓目錄共約 22 MiB。核對兩組初始化、洗牌、原始場重建、108 份 OBJ 及六份 checkpoint 摘要，E0 部署摘要未變。75 項相關測試、Studio E0 回歸及兩種 E2d 報告視窗擷取通過。test 未推理。

| 種子 | single 同時命中 | multi 同時命中 | single IoU | multi IoU |
|---|---:|---:|---:|---:|
|17|2/8|2/8|.4054|.3969|
|29|2/8|2/8|.4529|.4252|
|43|2/8|2/8|.4368|.4266|

每次高度、拓撲各 4/8。48 個 val 預測全部靜態通過，Euler 均為 2，只有高實心命中。通孔 0/24，扁平 0/24（最低高寬比 .898，上限 .5），兩項請求有重疊。例為 multi-17/flat-bored-0，比例 1.892、Euler 2，兩項皆錯。每句對三個未見底形計 IoU，但提示未指定截面長短軸，故無法唯一復原目標，主指標仍按八句計。相同類型字詞搭配未見句型，只測先驗輸出，未測完整生成與精修。三種子皆未改善，不能由此推論多措辭普遍有害。

重現須有已建置的原生工具及專案虛擬環境。以下輸出路徑須不存在。原始報告在 workspace/ed/e2d 與 e2d-prior 的 scores.json，SHA-256 依序為 `a3dd91c47fd3627bf215ae6d2b04f1858e9497b20f69974a61526f556c868cb7`、`e63e120977676cd1386f3b578e558b6546fa33e6d1a8b537324bb779fff34e47`。重跑以指標和幾何核對，報告含耗時。

```bash
timeout 300 .venv/bin/python scripts/prepare_pairs.py workspace/ed/e2d-replay
timeout 300 .venv/bin/python scripts/study_pairs.py workspace/ed/e2d-replay workspace/ed/e2d-replay-prior
```

**E2e 建議**　沿用相同資料、成本與安全檢查，比較直接提供高度與通孔屬性的診斷組和文字組，分列已見與未見句型。直接提供屬性僅用於定位瓶頸。若仍無法學得扁平與通孔，優先查場預測與損失。若兩者恢復，再查文字條件傳遞。不開 test、不延長同組訓練。

## E2e 事前固定 · 文字與顯式屬性診斷

凍結 E2d 資料摘要、multi 108 筆順序與所有短訓設定，17/29/43 各重訓 text、attributes 一次，CPU 兩執行緒、總計 300 秒、256 MiB。text 必須重現 E2d multi 的八句 val 網格與初始化、洗牌，否則停止歸因。attributes 以請求明示高／扁、實心／通孔兩個符號乘 128 維兩個正交交替正負基底再單位化，無截面或場資訊。只供離線對照，未驗證文字解析泛化。兩組以相同三個 val 底形計 IoU，分列已見句型 12 句與未見句型 8 句，test 不推理。屬性組僅四種獨立輸入，重複句不當作獨立證據。沿用原生靜態與比例、拓撲判準，拒絕未知計零。每種子未見句同時命中嚴格改善、無流失或新增安全失敗才記為整體診斷收益。分項逐種子看扁平與通孔是否各自恢復。未恢復的屬性轉查場預測與損失，恢復者查文字條件傳遞。無論結果不升級部署。

### E2e 結果 · 比例改善，通孔仍失敗

313b265，沿用 E2d 的虛擬環境與原生工具，輸出須為新目錄。實跑輸出 workspace/ed/e2e，scores.json SHA-256 為 `14085eadbdd74be80c06a41019ce4de9f6085c36a415ef0fd7c850843d7d1c75`。六次訓練迴圈共約 76 秒，產物約 22 MiB。

```bash
timeout 300 .venv/bin/python scripts/study_pairs.py workspace/ed/e2d workspace/ed/e2e-replay --attributes workspace/ed/e2d-prior/scores.json
bash scripts/studio.sh --study workspace/ed/e2e/scores.json
```

每格依序為 text / attributes。已見與未見指句型，兩者都使用 val 底形。每種子屬性組四種條件的重複句型均產生相同網格。

|種子|已見同時命中 /12|未見同時命中 /8|未見比例 /8|未見拓撲 /8|未見 IoU|
|---|---|---|---|---|---|
|17|3 / 3|2 / 2|4 / 6|4 / 4|.3969 / .5956|
|29|3 / 6|2 / 4|4 / 8|4 / 4|.4252 / .6216|
|43|3 / 6|2 / 4|4 / 8|4 / 4|.4266 / .5734|

文字組重現 E2d multi 全部 24 筆未見句記錄。所有 120 次抽面靜態通過，核對 OBJ 與六份 checkpoint 摘要。兩組皆只在實心要求命中拓撲。屬性組未見扁平比例由 0/12 改善到 10/12。17 的 flat-solid 比例 .5053 超出 .5，保留失敗，未達所有種子同時命中皆改善的判準。76 項相關測試、Studio E0、E2d 與 E2e 擷取通過。test 未推理，部署不變。

**事後定位**　合併已見與未見句，逐筆將兩組 *-bored-*.f32 按小端 float32 還原為 24³，檢查 [11:13,11:13,:]。60/60 在至少一個 Z 層的中心四格全為負值，目標要求中央直通區在每一層皆空。抽面前已違反條件。此檢查只定位中央堵塞，無法排除其他位置的小孔，也不能區分損失、模型容量與訓練步數的影響。

**E2f 建議**　固定顯式屬性與相同成本，先對照原 field_loss 和訓練期依實心／通孔配對差異區補強的符號損失。推理不提供目標遮罩，不手工挖孔。逐件檢查中央暢通、網格拓撲、比例與安全，防止以破壞實心件換取通孔。文字到屬性的學習仍待獨立驗證。

## E2f 事前固定 · 配對差異區符號監督

沿用 E2e 顯式屬性、資料與 17/29/43 各兩組，重播 attributes 與新增 delta。相同初始化、順序、25,361 參數、144 步、CPU 兩執行緒，合計限 300 秒與 256 MiB，固定末步，test 不推理。原組須逐筆重現 E2e 的 val 與已見句結果。僅在 train 依底形、高度、句型配對實心及通孔，取佔用 XOR 作遮罩。原 field_loss 加 0.5 倍逐件遮罩內平均 max(0,0.05−s·預測場)，內部 s=−1、外部 +1。推理無遮罩、無後處理。

每種子以四種獨立屬性為分母，另列八筆 val 與十二筆已見句重播。測中央四格全部 Z 嚴格正值、原生靜態通過、單一封閉分量且 Euler 0、高寬比達標四項同時成立才算通孔成功。實心沿用原門檻。每種子至少新增一種成功通孔、原命中與原比例正確項零流失、實心拓撲不退、所有輸出靜態通過才進下一輪確認。拒絕未知計零。未達標保留負例，不掃權重、不延長訓練、不升級部署。

### E2f 結果 · 只恢復一種子扁平通孔，保留原部署

實作 b3d8c57。沿用 E2e 環境與原生工具，輸出需新目錄。實跑 workspace/ed/e2f/scores.json SHA-256 為 `d50aa0a61fd2f1fd1f70654b0ee276b6e46cb2a5bbddb239b6603affc4bc82e9`。六次訓練迴圈合計約 76 秒，產物 22 MiB。

```bash
timeout 300 .venv/bin/python scripts/study_pairs.py workspace/ed/e2d workspace/ed/e2f-replay --difference workspace/ed/e2e/scores.json
bash scripts/studio.sh --study workspace/ed/e2f/scores.json
```

每格依序 attributes → delta。每種子四個屬性組合，五個句型的屬性輸入及網格相同，重播不增加獨立樣本。六個 checkpoint、120 份 OBJ 摘要已核對，原組重現 E2e，全部原生靜態通過。79 項相關測試、Studio E0、E2e 與 E2f 畫面擷取通過。test 未推理。

|種子|合格組合 /4|val 重播 /8|已見句重播 /12|val IoU|扁平通孔中央非正格數 /96|delta 判定|
|---|---|---|---|---|---|---|
|17|1→1|2→2|3→3|.5956→.5678|20→2|Euler 0，兩格未清空|
|29|2→1|4→2|6→3|.6216→.5196|16→0|孔暢通但比例 .7338，實心件 .5595 也退步|
|43|2→3|4→6|6→9|.5734→.5255|16→0|扁平通孔比例 .3993，達本輪必要條件|

三件扁平通孔均由 Euler 2 變 0，僅一件同時符合中央、比例與靜態條件。三件高柱仍為 Euler 2，中央各有 80 格非正。六件實心拓撲都保留。整體 5/12 → 5/12，三種子 IoU 皆下降。中央四格沿 Z 的離散檢查不能證明精確孔徑或連續運動安全。現有損失有局部效果，無法穩定兼顧全域形狀，不升級。

**E2g 建議**　停止調整同一損失的倍率。SpatialPrior 從 4³ 特徵插值至 24³，細節是否受限仍待驗證。固定 delta 與成本，隔離測試解碼端加入通用多頻座標特徵，對所有物件使用相同基底，不提供孔位或半徑。與 delta 和原組逐件比較，保護原比例、實心拓撲、靜態安全及整體 IoU，未見穩定收益即回退。

## E2g 事前固定 · 等寬多頻座標

固定 E2f 資料、delta 損失、屬性、模型與種子 17/29/43，逐種子重播 delta 並對照 fourier。僅改解碼器既有三通道座標表，各軸 x∈[−1,1] 加 0.25 cos(πx)+0.125 cos(2πx)，逐軸去均值、恢復原 RMS。低頻保留全域位置，偶函數提供對稱特徵。所有物件共用，不輸入類別專用孔位或半徑。只測這組壓縮基底，不推論所有 Fourier 編碼。每組 25,361 參數、144 步，CPU 兩執行緒，合計 300 秒、256 MiB，固定末步。test 不推理。

凍結 E2f scores.json SHA-256 d50aa0a61fd2f1fd1f70654b0ee276b6e46cb2a5bbddb239b6603affc4bc82e9，delta 須重現所有句型記錄。沿用 E2f 中央、比例、拓撲與靜態門檻。每種子相對 delta 及原 attributes 各至少新增一種完整通孔，原命中、比例、實心拓撲皆不得流失，全部靜態通過且該種子平均 val IoU 不低於兩基準才進下一輪。拒絕未知計零。兩組各四種條件，重複措辭僅核對一致性。失敗保留原部署、不掃頻率。

### E2g 結果 · 命中未增且新增拒絕，停止等寬頻率調整

c44d901，沿用 E2f 虛擬環境、原生工具與本機凍結報告。實跑 workspace/ed/e2g/scores.json SHA-256 為 `ad24eeade4383c0601532882758a69a30a97dc57f409da19ffd3c5739c1da981`。六次訓練迴圈合計約 76 秒，產物約 22 MiB。重跑用新目錄，需保留 E2f 原報告，含耗時的重跑報告摘要不同。

```bash
timeout 300 .venv/bin/python scripts/study_pairs.py workspace/ed/e2d workspace/ed/e2g-replay --fourier workspace/ed/e2f/scores.json
bash scripts/studio.sh --study workspace/ed/e2g/scores.json
```

表內順序為 attributes → delta → fourier。每種子各四種屬性。IoU 對完整預測場計算，含遭拒場，拒絕計零命中。

|種子|合格組合 /4|val IoU|fourier 扁平通孔|fourier 高柱通孔|
|---|---|---|---|---|
|17|1→1→2|.5956→.5678→.5113|中央非正格 2→0，比例 .4062，達標|Euler 2，堵塞|
|29|2→1→1|.6216→.5196→.5136|暢通但比例 .7713|原生拒絕 open or nonmanifold edge|
|43|2→3→2|.5734→.5255→.5597|中央非正格 0→9，Euler 2，失去命中|Euler 2，堵塞|

delta 12/12、fourier 11/12 靜態通過，總命中皆 5/12。fourier 只在 17 達到扁平通孔要求，畫面仍可見輪廓不平。29 高柱的五次拒絕是同一個屬性條件。事後逐一檢查兩組 24 份獨立條件場的六面邊界，僅該場在零起算 [14,9,23] 有一個非正格點。這是邊界接觸線索，尚未證實拒絕的唯一成因。沒有裁切或補洞重評。

重載六份 checkpoint，120 份原始場逐值重現，115 份靜態通過 OBJ 摘要一致，5 次拒絕，未知 0。81 項相關測試、Studio E0 回歸、E1 與 E2b–g 視窗擷取通過。test 未推理，部署摘要不變。

**決策**　結束本輪全域座標調整。結果只涵蓋上述壓縮編碼。下一步 E2h 先用已保存的場做離線誤差分解，量測目標通孔區、孔壁及遠側輪廓的誤差與軸向堵塞分布，排查細節與外形互相干擾。先定位再決定是否引入局部殘差分支，不增加短訓輪數。

## E2h 事前固定 · 配對場誤差分解

僅讀已封存 E2d val 三底形及 E2e attributes、E2f delta、E2g fourier 各三種子、四屬性。每屬性驗證五句同場只計一次，拒絕照列，無 test 或訓練。CPU 兩執行緒、單次 90 秒、輸出 8 MiB。核對報告與目標摘要、權重重播與原始場。不可覆寫、不得改原命中判定。

每對實心 S、通孔 B 取目標差集 H=S∖B，分孔道、孔壁（B 中與 H 共面的格）、外殼（S 內與外界共面的格）、其餘內部及物外，依序互斥。以負值為實體，按區列錯格、漏填與多填。另沿 Z 列中央四格非正數及整個目標孔截面堵塞，逐種子列配對切換造成 H 內正確挖空比例、H 外非預期佔用翻轉數／|H|。三底形為對照，非獨立預測。若 delta 同一高度跨三種子均有 H 外翻轉多於 H 內正確挖空，優先研究限制局部更新外溢；若高柱三種子均過半目標層中央四格全堵，先研究長軸連續監督。兩者都成立則後者優先且須監測外溢。否則保留診斷，不據此啟動新分支。
