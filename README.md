# GENESIS Lite v0.10.1 — Critic Repair & Continuous Geometry

最新四域訓練與獨立部署見 [Python 訓練、混合蒸餾及 C++ 執行指令](docs/NATIVE_TRAINING.md)。

本機 CUDA 環境、訓練命令與已訓練範例請見 [訓練手冊](TRAINING.md)。

後續研發請從 [研發總計畫](PROJECT_PLAN.md) 開始，再依任務閱讀 [架構與框架選型](docs/ARCHITECTURE_PLAN.md) 或 [G2 實施與驗收手冊](docs/G2_IMPLEMENTATION_PLAN.md)。三份文件以 v0.10.1 為程式起點，提案與現行功能分開記錄。

最高規格：根目錄 `AGENTS.md`（MAB-1.1 原樣保留）與 `BASELINE_AUDIT.md`。本版執行已核准 G2（建模），不降低 M1 超擬真與 M2 自主世界終局，也不改動 G1/G3/G4/G5 的原有接口。版本詳細成果與限制見 `docs/QUALITY_v0.10.0.md`、`docs/HANDOFF_v0.10.0.md`。此為可訓練的三維生成及精修工程版本，不是已達超擬真的模型。


## v0.10.1：G2 專項更新（優先使用 Expected-field Critic）

本次不修改其他專家、世界核心、物理或渲染。MAB-1.1 不變。舊 `--refiner` 保留作對照；推薦明確指定 `--expected`。新 `--ranker` 是多指標學習排序實驗分支，煙霧測試通過，長訓練未完成，不列為正式品質證據。詳見 `docs/G2_QUALITY_v0.10.1.md`。舊版基礎幾何 checkpoint 可沿用；新 critic checkpoint 必須配對原 base SHA-256。所有模型權重、外部資料集及訓練產物仍不隨 ZIP 附送。

### 重現驗收（PowerShell，每行一條命令）

```powershell
python -m pip install -e ".[test,geometry]"
python -m pytest -q -rs
python -m genesis_lite geometry demo-data --data workspace/g2_data --count 100 --resolution 24 --seed 300
python -m genesis_lite geometry train --data workspace/g2_data --out workspace/base.pt --resolution 24 --channels 16 --latent 8 --conditioning spatial_anchor --codec-epochs 35 --flow-epochs 60 --batch 8 --lr 0.001 --seed 42
python -m genesis_lite geometry train-refiner --checkpoint workspace/base.pt --data workspace/g2_data --out workspace/legacy.pt --epochs 20 --batch 8 --pairs 2 --seed 90210
python -m genesis_lite geometry train-expected --checkpoint workspace/base.pt --data workspace/g2_data --out workspace/expected.pt --epochs 20 --batch 8 --seed 90210
python -m genesis_lite geometry benchmark-ranked --checkpoint workspace/base.pt --expected workspace/expected.pt --legacy workspace/legacy.pt --data workspace/g2_data --out workspace/critic_eval.json --steps 32 --iterations 1 4 8 --seeds 42 43 --limit 10
python -m genesis_lite geometry generate --checkpoint workspace/base.pt --expected workspace/expected.pt --prompt "round ring with a central hole" --geometry-steps 32 --refinement-iterations 4 --seed 42 --out workspace/ring
```

### 連續幾何細節

```powershell
python -m genesis_lite geometry detail-data --data workspace/detail_data --count 50 --resolution 64 --seed 701
python -m genesis_lite geometry train-detail --data workspace/detail_data --out workspace/detail.pt --coarse 24 --fine 64 --epochs 15 --points 2048 --seed 77
python -m genesis_lite geometry benchmark-detail --checkpoint workspace/detail.pt --data workspace/detail_data --out workspace/detail_eval.json
python -m genesis_lite geometry detail --field workspace/ring/field.npy --checkpoint workspace/detail.pt --prompt "round ring with a central hole" --resolution 64 --out workspace/ring_fine
```

`detail` 使用同一粗幾何及固定權重產生新細節版本，輸出 `field.npy`、`mesh.obj`、`rules.json`、`report.json`。64³ 是實驗解析度而非最終品質限制；`--resolution`、`--chunk`、`--max-faces` 可設定，完整網格抽取仍有 512³ 防護上限及動態 RAM 檢查。`query-detail` 可查詢指定 Nx3 float32 正規化座標的 `.npy` 檔，不需要生成整個高解析度體積。例：

```powershell
python -m genesis_lite geometry query-detail --field workspace/ring/field.npy --checkpoint workspace/detail.pt --prompt "round ring with a central hole" --points workspace/points.npy --out workspace/sdf_values.npy
```

新的結構／物種仍可透過既有 `rules.json` / runtime registry 在訓練後加入，不必改模型權重。生成資產目前只保證靜態網格契約，動態生物仍需要外部骨架／碰撞／物理定義；不保證未知形態的自由語意生成。若將未見語意交給細節模型，它可能推測錯誤，因此此步是可選，不能當作已驗證的增強。原有命令見下方 v0.10.0 內容。

## 新版 G2 使用方式（Windows PowerShell）

在已安裝對應 CPU/CUDA PyTorch 的虛擬環境中：
```powershell
python -m pip install -e ".[test,geometry]"
python -m genesis_lite info
python -m pytest -q -rs
python -m genesis_lite geometry --help
```

新模組 `genesis_lite/gre/`，可使用 `python -m genesis_lite geometry` 或 `genesis-geometry`，原來訓練、渲染、分鏡、世界編輯命令仍適用。教師權重、學生權重及資料集不隨 ZIP 附上。

### 1. 訓練真正的三維生成網路
```powershell
python -m genesis_lite geometry demo-data --data workspace/gre_data --count 100 --resolution 24 --seed 300
python -m genesis_lite geometry train --data workspace/gre_data --out workspace/gre.pt --resolution 24 --channels 16 --latent 8 --conditioning spatial_anchor --codec-epochs 35 --flow-epochs 60 --batch 8 --lr 0.001 --seed 42
python -m genesis_lite geometry train-refiner --checkpoint workspace/gre.pt --data workspace/gre_data --out workspace/gre_refiner.pt --epochs 20 --batch 8 --pairs 2
```
`global` 是對照方案；`spatial_anchor` 先建立依文字變化的粗三維潛空間，再學習其殘差分布。24³ 是本次 CPU 實驗解析度，不是終局限制。模型配置支持可調解析度（16–128，4 的倍數）、寬度與 latent；超過參考後端能力應改用稀疏/分塊方法。現階段 dense SDF 有立方記憶體成本；記憶體管理是軟預算而非固定 GPU 型號。訓練顯存不足可改 batch、模型配置或 CPU；尚無 GRE 專用 GPU OOM 訓練續跑。Refiner 的 pair cache 有 RAM 預檢，正式大量資料須改成磁碟分片。

### 2. 獨立控制幾何生成與自主精修步數
```powershell
python -m genesis_lite geometry generate --checkpoint workspace/gre.pt --prompt "round ring with a central hole" --geometry-steps 32 --seed 42 --out workspace/ring_initial
python -m genesis_lite geometry generate --checkpoint workspace/gre.pt --refiner workspace/gre_refiner.pt --prompt "round ring with a central hole" --geometry-steps 32 --refinement-iterations 4 --seed 42 --out workspace/ring_refined
python -m genesis_lite geometry preview --field workspace/ring_refined/field.npy --out workspace/ring_clay
```
`geometry-steps` 是三維 latent flow 數值積分步；`refinement-iterations` 是另一個可學習殘差/critic 的迭代上限；原有 Appearance steps 和 renderer SPP 不受其影響。候選接受前檢查拓撲及鎖定區域；學習 critic 可能誤判，不保證增加步數一定改善實際品質。預設精修為 0（需明確選擇）。輸出版本目錄不得覆寫。`field.npy` 是 normalized SDF、`mesh.obj` 是三角網格、`rules.json` 是新的世界定義、`report.json` 記錄模型 hash、步數、候選分數及拓撲。**目前匯出只有靜態視覺幾何，沒有 UV、rig 或驗證過的碰撞代理。禁止自動標示 dynamic；後續 G4 要另行建立視覺／物理一致性。**

### 3. 多視角參考修正（與純文字分開）
```powershell
python -m genesis_lite geometry observe --field workspace/gre_data/shape_00021.npy --axes 0 1 --out workspace/views.json
python -m genesis_lite geometry refine --field workspace/ring_initial/field.npy --views workspace/views.json --prompt "reference-guided geometry" --iterations 8 --out workspace/reference_refined
python -m genesis_lite geometry reconstruct --views workspace/views.json --resolution 24 --prompt "reference hull" --out workspace/reference_hull
```
`observe` 從既有 SDF 取量化正交 first-hit depth，0/1 軸各正反；範例僅示範資料契約，實際使用需同物件對齊的深度觀測，並非自動從任意 RGB 照片取得 3D 深度。`--lock` 可接受與 field 同 shape 的 bool `.npy`（已確定的鎖定體素）。矛盾或空觀測、與 lock 衝突、非法 topology 會拒絕。`reconstruct` 是不依賴神經模型的最大體積 depth hull 對照，不知道未觀測區域的真值。

### 4. G2 Benchmark：不同機制分開評估
```powershell
python -m genesis_lite geometry benchmark --checkpoint workspace/gre.pt --data workspace/gre_data --steps 4 8 16 32 64 --iterations 0 1 4 8 --seeds 42 43 --limit 10 --out workspace/gre_steps.json
python -m genesis_lite geometry benchmark-text --checkpoint workspace/gre.pt --refiner workspace/gre_refiner.pt --data workspace/gre_data --steps 32 --iterations 0 1 4 8 --seeds 42 43 --limit 10 --out workspace/gre_text.json
python -m genesis_lite geometry benchmark-controls --checkpoint workspace/gre.pt --data workspace/gre_data --limit 10 --out workspace/gre_controls.json
```
正式驗收取消 `--limit`，加入多來源未見物件/拓撲及真實教師、多視角灰模盲測。合成 paired benchmark 無法代替開放式生成品質。

### 5. 載入已生成網格至 GENESIS 世界（無須重訓語意模型）
```powershell
$r = Get-Content workspace/ring_refined/report.json -Raw | ConvertFrom-Json
$json = @{objects=@(@{kind=$r.kind; dynamic=$false; position=@(0,0,1)})} | ConvertTo-Json -Depth 5
[System.IO.File]::WriteAllText((Join-Path (Get-Location) "workspace/draft.json"), $json, [System.Text.UTF8Encoding]::new($false))
python -m genesis_lite instantiate --rules workspace/ring_refined/rules.json --draft workspace/draft.json --physics reference --renderer reference --save-world workspace/gre_world.sqlite --out workspace/gre_world.png
python -m genesis_lite serve --world workspace/gre_world.sqlite --physics reference --renderer reference
```
規則資料可於推理後獨立註冊並由既有引擎觀測；目前尚未在自然語言 planner 中自動呼叫 GRE，也沒有多專家共享幾何 latent 訓練。`docs/GEOMETRY_TEACHERS.md` 提供外部教師和真實資產匯入；`geometry import-obj --mesh ... --metadata ... --data ... --resolution 24` 支援閉合三角網格。原始授權必須逐一審查。

---

## 沿用的 v0.9 雙軌使用說明（歷史實驗結果不代表 v0.10 最終品質）

自主造物研究系統。本版優先驗證超擬真所需的兩條品質路徑，而非宣稱已實現超擬真：

- **A：語意、分鏡、空間建模、姿勢／動作、時間一致性。** 輸出有雜湊的世界狀態取樣；不需要渲染器。
- **B：世界空間 PBR、UV／Normal、光影、渲染品質。** 讀取 A 的凍結狀態，不重新生成物件或推進物理。

51 passed / 3 skipped，CPU。MuJoCo / Mitsuba / CUDA、真實 Qwen 語意與真實 PBR 訓練未完成實機驗證。**未達超擬真或語意品質閘門。** 不包含教師／學生權重、外部資料集、訓練產物與二進位檔。既有 v0.8 訓練、API、世界編輯與材質承諾仍保留；完整舊版命令見 `docs/README_v0.8.0.md`，舊文件中的數字為歷史紀錄。

## 1. 安裝與測試

Python 3.10+（推薦 3.11/3.12）。依設備安裝 PyTorch CPU 或 CUDA wheel，見 https://pytorch.org/get-started/locally/ 。不硬編碼 GPU 型號、VRAM；沿用可配置的記憶體／參數預算。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install -e ".[test]"
python -m genesis_lite info
python -m pytest -q -rs
```

Linux 啟用方式 `source .venv/bin/activate`。以下命令在專案根目錄執行。外部依賴視需求安裝：

```powershell
python -m pip install -e ".[language,physics,render]"
python -m pip install -U huggingface_hub
# CUDA 且需要 4-bit 時再裝
python -m pip install -e ".[quant]"
```

可選 C++ 原生求交（建議 Release；不預先編譯）：

```powershell
cmake -S native -B build/native -DCMAKE_BUILD_TYPE=Release
cmake --build build/native --config Release
# 依編譯器實際產生路徑設定，Visual Studio 通常為下列路徑：
$env:GENESIS_MESH_LIBRARY = (Resolve-Path build/native/Release/genesis_mesh.dll).Path
```

Linux 一般是 `export GENESIS_MESH_LIBRARY=$(realpath build/native/libgenesis_mesh.so)`。沒有原生庫時使用 NumPy，速度可能明顯較慢。

## 2. A：不依賴外部模型／渲染的分鏡與世界驗證

```powershell
python -m genesis_lite.cinema_cli demo --out workspace/v9_demo
python -m genesis_lite.cinema_cli capture --world workspace/v9_demo/world.json --story workspace/v9_demo/storyboard.json --physics reference --curve smooth --out workspace/v9_demo/capture.jsonl
```

`demo` 生成有 UV 的中空花瓶、木桌、黃銅球、具單關節的桌上動態雕塑、程序化八通道材質與獨立三組光源。**此為手工／程序化診斷樣本，不是模型自由生成或真人資產。** `capture` 產出 `capture.jsonl` 與 `capture.report.json`，供 B 重用。每個樣本有 `tick`、`world_tick`、`shot`、`frame_hash`、`state_hash`（排除攝影機）、`identity_hash`（含幾何與材質身分）、世界快照及構圖指標。每個物理 tick 皆更新，即使不輸出畫面。`stride_ticks=4` 且 dt=1/60 時為 15 fps；示例採 10 ticks/6 fps 以加快診斷。切鏡不重啟模擬。

可調整 `storyboard.json`：`start/end` 是從零開始的局部 tick，shot 為半開區間；各 shot 長度必須整除 `stride_ticks`。`cameras` 的 tick 為鏡頭局部 tick，`eye/target` 單位 m，`fov` 為垂直視角。`track` 指物件 ID，eye/target 改為相對該物件 AABB 中心。`motions` 指定 actor、開始 tick、以秒為單位的 keyframes、關節 target（弧度）、可選 root velocity（m/s），loop 必須閉合，不能和自主代理同時控制 root velocity。馬達目標由物理求解器追蹤，不是直接修改關節位置。`--curve linear` 保留原策略，`smooth` 是有界 smoothstep，關節目標每段端點速度為零；不是動作捕捉或最優控制。

`capture --world` 可接 raw World JSON、v0.8/v0.9 timeline JSON 或 SQLite journal（驗證當前 keyframe 雜湊、取其當前 snapshot；不重演舊歷史），保留原本絕對時間，story 使用相對時間。新 backend 是獨立 rollout，不表示與舊 backend 的歷史數值相同。`--max-ticks` 預設 36,000，可依設備調整，非物件數架構上限；JSONL 保存每個取樣的完整狀態，長場景檔案會成長，未來再改為壓縮 delta capture。輸出目錄／檔案不覆寫，重跑請使用新路徑。

### 2.1 幾何接地的分鏡規劃

```powershell
python -m genesis_lite.cinema_cli plan-shots --world workspace/v9_demo/world.json --intent configs/shot_intents.example.json --out workspace/v9_demo/compiled_story.json
```

`ShotIntent` 指定 subject IDs、wide/medium/close、front/left/right/reverse、static/push/orbit、duration ticks；編譯器根據物件 AABB、畫面長寬比與 FOV 求鏡頭距離。可在 `compiled_story.json` 加入 motion tracks。自動構圖只保證初始幾何包圍體的近似 framing，不保證遮擋、劇情或攝影美學。

若已下載 Qwen 學生，可改用受限模型輸出 ShotPlan（尚未實測外部權重，不宣稱已訓練專屬分鏡模型）：

```powershell
python -m genesis_lite.cinema_cli plan-shots --world workspace/v9_demo/world.json --student models/qwen3-0.6b --prompt "Establish the table, then track the sculpture in a close shot" --out workspace/v9_demo/neural_story.json
```

可加 `--adapter workspace/semantic-lora`、`--quant4` 或 `--offload`（後兩者不可同時使用）。模型輸出必須通過 schema、registry、時長及 geometry compiler；失敗不偷偷回退規則。先以明確意圖測試 compiler，再測語意模型，分開報告。

### 2.2 語意資料、蒸餾及品質閘門

沿用 Qwen3-8B 離線教師與 Qwen3-0.6B 學生，教師及預訓練權重不打包。

```powershell
hf download Qwen/Qwen3-0.6B --local-dir models/qwen3-0.6b
hf download Qwen/Qwen3-8B --local-dir models/qwen3-8b
python -m genesis_lite.cinema_cli semantic-data --split train --count 240 --out workspace/train.jsonl
python -m genesis_lite.cinema_cli semantic-data --split val --count 120 --out workspace/val.jsonl
python -m genesis_lite.cinema_cli semantic-data --split test --count 240 --out workspace/test.jsonl
python -c "from pathlib import Path; p=Path('workspace'); (p/'semantic.jsonl').write_bytes((p/'train.jsonl').read_bytes()+(p/'val.jsonl').read_bytes())"
python -m genesis_lite distill-scenes --teacher models/qwen3-8b --data workspace/semantic.jsonl --out workspace/distilled.jsonl
python -m genesis_lite train-semantic --base models/qwen3-0.6b --data workspace/distilled.jsonl --out workspace/semantic-lora --epochs 2
python -m genesis_lite evaluate --student models/qwen3-0.6b --adapter workspace/semantic-lora --data workspace/test.jsonl --out workspace/student.json --nll
```

新的合成語意資料涵蓋中英文、組合、材質、尺寸、動靜態、支撐、追加至既有物件、巢狀關係及同種類分組。測試模板／registry 變體隔離，仍不代表真實自然語言分布；不可拿 test 蒸餾或調參。`benchmark.py` 評分對照祖先關係圖，不只對照種類數量。既有 scaling gate 保留總體 Exact Match ≥85%、同尺度基準／強教師差距 ≤5pp、同 tokenizer NLL 參考曲線 ≤110%；新增每類 ≥10 筆、Exact Match ≥70%、與同尺度與教師分組差距 ≤10pp。以上為本案驗收門檻，不是 OpenAI 官方參數－準確率公式。各基準模型須在同一檔案、相同 protocol 下實跑；正式配置與比較命令見 `docs/QUALITY_PROTOCOL.md`，不得以規則解析器替代模型。外部教師/學生未實測，當前精準率未知。

## 3. B：凍結世界渲染、材質與光影

```powershell
python -m genesis_lite.cinema_cli render --capture workspace/v9_demo/capture.jsonl --assets workspace/v9_demo/assets --renderer reference --width 480 --height 270 --every 8 --out workspace/v9_demo/preview
python -m genesis_lite.cinema_cli relight --capture workspace/v9_demo/capture.jsonl --assets workspace/v9_demo/assets --lights workspace/v9_demo/lights.json --frame 0 --renderer reference --width 480 --height 270 --out workspace/v9_demo/relight
```

每次輸出 PNG、contact_sheet、report.json；驗證 A 的檔案與 frame 雜湊及外部材質資產雜湊。光影比較僅改 lights，非光源 hash 必須一致；不動世界物理。`--aa 2` 是每軸 2× 超取樣（4× 像素數）；`--exposure` 是固定 EV，避免逐幀自動曝光漂移。`--max-pixels` 為可調安全預算，長寬比須符合 A。`--every` 選擇輸出間隔，報告 sampled_fps；不是補幀。參考渲染器支援 Normal map 的切線座標、bilinear 貼圖、UV 對齊與 filmic tone map；任意 SDF 的 normal mapping 需先有明確 UV 網格，不假造。沒有完整 GI、真實皮膚 SSS、毛髮或電影品質光照；這不是正式高擬真後端。

### 3.1 材質訓練與獨立評估

```powershell
python -m genesis_lite demo-data --data workspace/material_demo --count 32 --size 32
python -m genesis_lite train-native --data workspace/material_demo --out workspace/legacy.pt --epochs 12 --batch 4 --width 32 --channels 16 --latent 4 --size 32 --objective legacy
python -m genesis_lite train-native --data workspace/material_demo --out workspace/balanced.pt --epochs 12 --batch 4 --width 32 --channels 16 --latent 4 --size 32 --objective balanced
python -m genesis_lite eval-material --data workspace/material_demo --checkpoint workspace/balanced.pt --split val --seeds 42 43 44 --steps 12 --integrator euler --out workspace/material_eval.json
```

`legacy` 保留 v0.8 loss，`balanced` 增加 Metallic 分類平衡連續 BCE／均值約束與 Albedo/Roughness 細節梯度損失。Euler 是本版預設（Heun 多一次速度求解且本次小資料未改善），可用 `--integrator heun` 做對照或在 Settings 設 `material_integrator: heun`。評估區分 codec reconstruction 與多種子條件生成 paired diagnostics，不把合法範圍或低重建誤差當超擬真。真實材質應使用 [ambientCG](https://ambientcg.com/) 等有授權、多通道對齊資料，依 `docs/README_v0.8.0.md` 的 ambientcg-index/rankings 命令處理並建立獨立 test split。模型 checkpoint 格式仍為 v8（結構未改，只有訓練 objective、取樣和品質報告擴充），不用為換渲染器而重訓。

## 4. 使用者後續實機驗收（兩部分獨立）

A：使用相同 storyboard 在 MuJoCo 重新 rollout，保留兩份 capture 比較動作、關節、根速度、支撐、碰撞與時間。不要把不同 solver 的世界結果當作僅更換渲染器。

```powershell
python -m genesis_lite.cinema_cli capture --world workspace/v9_demo/world.json --story workspace/v9_demo/storyboard.json --physics mujoco --out workspace/v9_demo/capture_mujoco.jsonl
```

B：先使用 CPU 已驗證的 capture 測 Mitsuba，單獨排除物理影響。再測 MuJoCo capture＋Mitsuba。

```powershell
python -m genesis_lite.cinema_cli render --capture workspace/v9_demo/capture.jsonl --assets workspace/v9_demo/assets --renderer mitsuba --variant scalar_rgb --width 960 --height 540 --every 8 --out workspace/v9_demo/pathtrace_cpu
python -m genesis_lite.cinema_cli relight --capture workspace/v9_demo/capture.jsonl --assets workspace/v9_demo/assets --lights workspace/v9_demo/lights.json --renderer mitsuba --variant cuda_ad_rgb --width 960 --height 540 --out workspace/v9_demo/pathtrace_cuda
```

設定 Mitsuba SPP：在 config（例如 `configs/v8.json` 的複本）設 `render_spp` 為 64/128/256，透過 `python -m genesis_lite.cinema_cli --config <file> render ...`。Mitsuba variant 是否可用由本機安裝與 GPU 決定。明確指定 backend 時缺套件會報錯，不自動回退。CPU/CUDA 正式測試：`python -m pytest -q -rs`，查看三個 optional 測試是否真正通過。

## 5. 文件與優化方向

- `docs/QUALITY_v0.9.0.md`：本版品質驗收矩陣、實驗結果與已知限制。
- `docs/TEST_RESULTS_v0.9.0.txt` 與 `docs/results_v0.9/`：原始測試/實驗報告。
- `docs/README_v0.8.0.md`：原有訓練、語意 scaling、API、世界編輯等完整命令。
- `AGENTS.md`：積木式規範及後續交接。`docs/Architecture_v0.4.0.md`：原始願景。

下一步以真實資料與實機測量優先，不用更多程序化展示取代真正的語意、動作、建模或超擬真品質。禁止把測試跳過當通過。正式模型與世界生成仍未完全共享 3D/4D latent。
