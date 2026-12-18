# GENESIS Lite v0.8.0

自主生成式世界研究系統：空間接地語意規劃、可註冊造物規則、持久世界材質、多通道神經生成、物理與渲染後端、獨立情緒與事件時間軸。

**交付定位：CPU 已驗證的研究工程版本，不是已完成超擬真模型或已達語意品質門檻的正式產品。** 本版不包含教師、學生預訓練權重、外部資料集、訓練產物或二進位檔。請先閱讀 `docs/REVIEW_v0.8.0.md`、`docs/QUALITY_PROTOCOL.md` 與 `docs/TEST_RESULTS.txt`。

## 1. 安裝與環境

Python 3.10+；建議 3.11/3.12（外部 wheels 相容性較易管理）。PyTorch 依實際 GPU/OS 由 https://pytorch.org/get-started/locally/ 選擇安裝，無固定 GPU 型號或 VRAM 限制。Windows PowerShell 範例（Linux 使用 `source .venv/bin/activate`）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install -e ".[test]"
python -m genesis_lite info
python -m pytest -q -rs
```

需要語言模型、MuJoCo、Mitsuba 時再安裝：

```powershell
python -m pip install -e ".[language,physics,render]"
# NVIDIA CUDA 且需要 4-bit QLoRA / 推理時：
python -m pip install -e ".[quant]"
python -m pip install -U huggingface_hub
```

這些是候選版本範圍，外部後端及 Hugging Face 路徑未於本交付容器完成實機驗證。安裝後先執行 tests；不能把 optional skip 視作 pass。所有命令在專案根目錄執行。CLI 新入口 `python -m genesis_lite` / `genesis-lite`，避免與 Genesis World 的 `genesis` package 衝突。舊版 source/checkpoint 留在原 ZIP，不在主線維護；不直接載入舊 checkpoint 或歷史 journal。歷史世界須先匯出純 World snapshot 再驗證導入，新版不提供任意舊 journal 自動遷移。

## 2. 無外部權重的快速驗證

```powershell
python -m genesis_lite demo-data --data workspace/demo --count 32 --size 64
python -m genesis_lite train-native --data workspace/demo --out workspace/native.pt --epochs 5 --size 64 --batch 4
python -m genesis_lite eval-material --data workspace/demo --checkpoint workspace/native.pt --split val --out workspace/material-report.json
python -m genesis_lite plan --draft configs/realism_plan.json --physics reference --renderer reference --save-world workspace/world.sqlite --out workspace/preview.png
python -m genesis_lite material --world workspace/world.sqlite --native-checkpoint workspace/native.pt --object-id g1-0 --assets workspace/assets --physics reference --renderer reference --save-world workspace/world.sqlite --out workspace/preview-material.png
python -m genesis_lite serve --world workspace/world.sqlite --reference-planner --native-checkpoint workspace/native.pt --assets workspace/assets --physics reference --renderer reference
```

開啟 http://127.0.0.1:7860/ 。本機 JSON/world inspector、時間軸、分支、事件、IK、生成材質與渲染。ReferencePlanner 是明確命令文法，例如 `create 2 red spheres and 1 blue box right of g0`，不是神經模型；不會偷偷替神經語意 benchmark 代答。預覽不等於超擬真。`workspace/` 可自行刪除後重跑，但應先備份重要世界。

## 3. 強教師、預訓練學生與語意蒸餾

預設教師 Qwen3-8B，資源不足用 Qwen3-4B（教師降級會影響標籤品質）。學生 Qwen3-0.6B，LoRA/QLoRA。選用成熟、同系列、文字模型及標準 Transformers 路徑；非宣稱為 2026 最強模型。教師僅離線，學生預設總預算 1B 可調，教師不受此上限。模型卡 Apache-2.0，請自行確認各版本與使用授權。

```powershell
hf download Qwen/Qwen3-0.6B --local-dir models/qwen3-0.6b
hf download Qwen/Qwen3-8B --local-dir models/qwen3-8b
python -m genesis_lite make-semantic-data --out workspace/semantic.jsonl --count 128
python -m genesis_lite distill-scenes --teacher models/qwen3-8b --data workspace/semantic.jsonl --out workspace/distilled.jsonl
python -m genesis_lite train-semantic --base models/qwen3-0.6b --data workspace/distilled.jsonl --out workspace/semantic-lora --epochs 2
```

`distill-scenes` 會拒絕非法或偏離已知真值的答案並寫出 `.rejected.jsonl`。如果 accepted 為零或缺 train/val split，先修資料，不能繞過驗證。現有 `make-semantic-data` 是程序化空間關係樣本工廠，不是大型語意資料集。真實資料需要增加同義詞、多語、混合物件、空間約束、未見 registry 與經人工檢驗的標籤。模型是 hard-output SFT 蒸餾，不是 logits KD。`--quant4` 需要 CUDA + bitsandbytes，`--offload` 使用 Accelerate 推理分片、不能與 `--quant4` 同時使用；訓練不使用推理 offload。若模型記憶體超預算，調整設定、換較小教師或在其他機器生成教師資料。不要硬改容量檢查。

## 4. 參數—語意品質評估（不可省略）

```powershell
python -m genesis_lite make-benchmark --out workspace/benchmark.jsonl --count 240
python -m genesis_lite evaluate --reference-planner --data workspace/benchmark.jsonl --out workspace/reference.json
python -m genesis_lite evaluate --student models/qwen3-0.6b --adapter workspace/semantic-lora --data workspace/benchmark.jsonl --out workspace/student.json --nll
python -m genesis_lite evaluate --student models/qwen3-0.6b --data workspace/benchmark.jsonl --out workspace/base06.json --nll
hf download Qwen/Qwen3-1.7B --local-dir models/qwen3-1.7b
hf download Qwen/Qwen3-4B --local-dir models/qwen3-4b
python -m genesis_lite evaluate --student models/qwen3-1.7b --teacher-baseline --data workspace/benchmark.jsonl --out workspace/base17.json --nll
python -m genesis_lite evaluate --student models/qwen3-4b --teacher-baseline --data workspace/benchmark.jsonl --out workspace/base4.json --nll
python -m genesis_lite evaluate --student models/qwen3-8b --teacher-baseline --data workspace/benchmark.jsonl --out workspace/base8.json --nll
python -m genesis_lite quality-gate --candidate workspace/student.json --references workspace/base06.json workspace/base17.json workspace/base4.json workspace/base8.json --teacher workspace/base8.json --out workspace/gate.json
```

較大基準可在其他機器測試，或明確加 `--offload` / `--quant4`；比較應採相同精度策略、鎖定模型 revision、tokenizer 與環境。若 tokenizer 或 NLL token count 不同則 scaling gate 不成立，需另找同 tokenizer 的參數尺度對照，不能改報告數值。若候選參數量不在參考範圍內，不外推。`quality-gate` exit code 2 代表未通過/未能評估。參考 parser 不具神經參數量，禁止拿來擬合。詳見 `docs/QUALITY_PROTOCOL.md`。實際 Qwen 品質尚未測定。

## 5. 真實 PBR 材質與共用世界編碼器

從 https://ambientcg.com/ 自行下載 CC0 材質（例如 Wood049、Metal032、Fabric030；選取相同解析度、同一材質的一組 Color、Roughness、Metalness、NormalGL/NormalDX）。每個解壓縮資產一個子目錄。`configs/material-labels.json` 僅為標籤格式例子，請依實際資產及目錄名修正；不要把未查證的材料類別當真值。無 metalness map 的確定非金屬可明確宣告 `--dielectric`，不可對未知材料一律設 0。輸出 manifest 放在 dataset root。資產 ID 依目錄名稱第一個 `_` 前綴分組，避免同資產不同解析度跨 split；只用每個資產的一種解析度。

```powershell
python -m genesis_lite ambientcg-index --root data/ambientcg --out data/ambientcg/materials.jsonl --labels configs/material-labels.json --dielectric Wood049 --dielectric Fabric030
python -m genesis_lite make-rankings --data workspace/distilled.jsonl --out data/ambientcg/ranking.jsonl
python -m genesis_lite train-native --data data/ambientcg --out workspace/native-real.pt --size 256 --width 256 --channels 128 --latent 16 --epochs 30 --batch 2
python -m genesis_lite eval-material --data data/ambientcg --checkpoint workspace/native-real.pt --split test --out workspace/material-real-report.json
```

上面容量/epoch 是起始配置非達標保證。小資料可能沒有 validation/test split，需增加不同資產，不可複製 train 到 test。八通道為 linear Albedo RGB、Roughness、Metallic、tangent-space OpenGL Normal XYZ。Native codec、latent flow 與 registry 排名共享 World Encoder 梯度（不是與 Qwen 做跨模組端到端訓練）。MatLat 是參考方向，未匯入其預訓練權重或完整多視角方法。已有真實 PBR 可不經生成直接提交：

```powershell
python -m genesis_lite material --manifest data/ambientcg/materials.jsonl --asset-id Wood049 --object-id g0-0 --world workspace/world.sqlite --assets workspace/assets --save-world workspace/world.sqlite
```

同物件已承諾的材質跨視角重用；明確要求重生成使用 `--force`，世界保留歷史分支。顏色鎖定是線性 albedo 統計控制，不保證受光後的像素顏色完全相同。視覺細節若為無 UV 的 SDF/CSG，部分貼圖路徑會拒絕，需先製作適合的 UV mesh。

## 6. 情緒專家、成熟物理與渲染

```powershell
python -m genesis_lite distill-emotion --teacher models/qwen3-8b --data configs/emotion_train.example.jsonl --out workspace/emotion-labels.jsonl
python -m genesis_lite train-emotion --data workspace/emotion-labels.jsonl --out workspace/emotion.pt
python -m genesis_lite generate --student models/qwen3-0.6b --adapter workspace/semantic-lora --native-checkpoint workspace/native-real.pt --emotion-checkpoint workspace/emotion.pt --prompt "Create two red spheres to the right of a wooden box" --texture --physics mujoco --renderer mitsuba --save-world workspace/new.sqlite --out workspace/render.png
python -m genesis_lite serve --world workspace/new.sqlite --bundle configs/bundle.example.json --physics mujoco --renderer mitsuba
python -m genesis_lite frames --world workspace/new.sqlite --assets workspace/assets --out workspace/frames --count 120 --stride 2 --renderer mitsuba
```

`emotion_train.example.jsonl` 是四筆格式/單元測試 fixture，必須擴充為真實多樣且分割好的事件語料才能建立有效情緒模型。閉環 policy 目前為規則式。`bundle.example.json` 需要按實際訓練權重路徑修改，預設指向 native.pt；無須呼叫外部教師。`--physics auto` / `--renderer auto` 在可用時採成熟後端，未安裝可走 reference 預覽；正式驗收必須顯式指定 `mujoco`、`mitsuba`，失敗應報錯，不准把 reference 產出標示成光追結果。物理 journal 綁定 backend，切換求解器須從 World snapshot 建立新時間線。Mitsuba `--variant scalar_rgb/llvm_ad_rgb/cuda_ad_rgb` 視實際安裝版本選擇。不能預設所有設備支援 GPU path tracing。

## 7. 資產、世界規則、事件紀錄

```powershell
python -m genesis_lite import-mesh --source data/character.obj --kind custom_character --out workspace/character.json
python -m genesis_lite --help
python -m genesis_lite instantiate --rules configs/rules/v7_creature.json --draft configs/v7_draft.json --save-world workspace/creature.sqlite --out workspace/creature.png
python -m genesis_lite export-scene --world workspace/world.sqlite --assets workspace/assets --out workspace/scene-export --physics reference --renderer reference
```

`import-mesh` 針對已三角化 OBJ，碰撞預設保守 AABB proxy；真實人物需自行提供已授權 mesh/UV/skin/morph/材質/rig 資產，不能視為人體生成。生物理論、骨架、質量、自由度、關節限位與運動配置皆在訓練後載入，不固化物種關節數。新物種能被註冊/建構，不代表模型必然理解未知自由語意。

JSON world/journal 與 `.sqlite` 世界儲存分開：SQLite 支援追加式事件及 keyframes、分支、區域索引、重播。事件 hash 可發現資料不一致，不是安全簽章；目前仍在記憶體保留 journal，未實現無界世界、分散式交易或完整 GSC 多觀測者因果排程。`configs/v8.json` 的可調 `object_budget`、`token_budget`、`parameter_budget` 是請求資源限制，不是模型固定 slot；全 registry 入 prompt 在大型世界會超 context，需要後續檢索/分區。

## 8. 下一步驗收

1. 真實 Qwen 教師/學生品質、資料拒絕率、同參數尺度基準；未達門檻不得稱語意完成。
2. 真實 PBR 多材質資料、金屬/非金屬分類、relighting 和同資產跨視角、光追實機品質。
3. MuJoCo/Mitsuba/CUDA 測試全部不跳過，加入質量守恆、穿模、接觸、GPU peak memory 及速度基準。
4. 真實人物/環境資產、SSS、毛髮衣物、世界空間多視角生成與共同 3D/4D 表示，對照直接影片生成。

參考文件與實作界線見 `docs/REVIEW_v0.8.0.md`、`docs/IMPLEMENTATION.md`、`docs/QUALITY_PROTOCOL.md`。原始終局保留於 `docs/Architecture_v0.4.0.md`，但其中歷史技術選型不凌駕 v0.8 現況。
