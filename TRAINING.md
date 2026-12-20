# GENESIS 本機訓練與驗證

現行研究見 [AL-1.3 §5](docs/ARCHITECTURE_LOCK.md) 與[研發計畫](PROJECT_PLAN.md)。下列指令僅適用既有基準，方案 G 的容量設定與共享模型待實作。

歷史 G2 基準見 [P0 第二階段，稀疏查詢與六面深度重建](docs/P0_DEPTH.md)。第一階段見 [P0 真實掃描、局部精修與拓撲驗證](docs/P0_SURFACE.md)。

既有四域訓練與獨立部署見 [Python 訓練、混合蒸餾及 C++ 執行指令](docs/NATIVE_TRAINING.md)。

從專案根目錄使用 Bash。實機環境為 Linux、Python 3.12.2、PyTorch 2.7.1+cu126、GTX 1080 Ti 11 GiB。專案 .venv 使用系統套件以重用現有 PyTorch。換主機時應重建虛擬環境。腳本會清除繼承的 PYTHONPATH，避免 ROS Foxy 的 Python 3.8 外掛干擾 Python 3.12。各次輸出獨立存入 workspace，首行會顯示目錄。

## 新硬碟與多輪實驗

最新權重與結果見 [G2 多輪對照、公開資料與三維教師](docs/G2_MULTIPASS.md)。下方舊實驗紀錄保留供對照。新格式 4 每個階段各訓練 EPOCHS 次。直接重用時請搭配 workspace/geometry-nFgRg3Ge/base.pt 和 workspace/detail-controlled/expected.pt。

### Qwen4 文字輸出蒸餾

已下載 [heterodoxin 社群模型](https://huggingface.co/heterodoxin/qwen4-35b-a3b-uncensored-gguf) 的 NU-IQ2_XS 文字 GGUF，未下載視覺投影及 MTP。模型卡標記 Apache-2.0。權重 22,499,003,680 bytes，SHA-256 為 f010aa1117c456f7705c7785131dd409fcbf9a48b9cf2b1cde9758caa762e6b8。來源 revision 及 LFS 資訊見 [snapshot](models/qwen4-35b-a3b-uncensored/snapshot.json)。要重新核對或補下載可執行 `python3 scripts/fetch_qwen4.py`。

已在 workspace/llama/build/bin 編譯支援 qwen4exp 的 CPU llama-server。訓練入口會在本機 127.0.0.1 暫開單一服務，預設 18941 埠、8192 context、6 threads、0 GPU layers，完成即關閉。教師透過 JSON Schema 輸出場景，再經 Plan、空間編譯及已有標註驗證。拒絕樣本存入同目錄的 rejected 檔。驗證集沿用原標註，測試集不給教師。教師關閉後才在 CUDA 上訓練 Qwen3-0.6B LoRA。預設 MODE=distill 仍用 Qwen3-8B。

```bash
MODE=qwen4 COUNT=12 EPOCHS=1 bash scripts/train_semantic.sh
```

若只需生成標註，使用 `bash scripts/distill_qwen4.sh 輸入.jsonl 新輸出.jsonl`。不接受 test split。輸出空白時請先看拒絕原因。只做輸出監督，未取得教師 logits。若需重建現有 CPU 後端，在全新工作目錄以 [llama.cpp 固定版](https://github.com/ggml-org/llama.cpp/tree/1f073164f92910765f9d4bbb1813af7b911f0d12) 原始碼和專案 .venv/bin/cmake 3.31.6 執行下列命令。可用 LLAMA_SERVER 指向新執行檔。

```bash
.venv/bin/cmake -S workspace/llama -B workspace/llama/rebuild -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_OPENSSL=OFF
.venv/bin/cmake --build workspace/llama/rebuild --target llama-server -j6
```

本機驗證使用 workspace/kd-c5cMQdHa/train.jsonl 兩筆。新增關係與 anchor 聯動的解碼限制後，[英文 1 筆通過](workspace/kd-qwen4/accepted.jsonl)，[繁中 1 筆拒絕](workspace/kd-qwen4/accepted.rejected.jsonl)，因 painted wood 簡化成 wood。較早一次四筆試跑遭中止，沒有列入。最終 [CPU 教師日誌](workspace/kd-qwen4/accepted.jsonl.server.log) 兩例解碼約 7.2 tokens/s，含提示處理共約 45 秒。僅用通過的 1 筆及原驗證集 2 筆訓練 1 epoch，accum=2。[學生 LoRA](workspace/kd-qwen4/adapter/training.json) 在 CUDA 重新載入後，[12 筆保留樣本](workspace/kd-qwen4/nll.json) 平均每 token NLL 從 0.339734 降到 0.310232。這是管線驗證，不能推論語意正確率或教師優劣。舊 Qwen3 實驗使用了不同數量的標註。

[專案回歸](workspace/detail-controlled/regression-final.log) 通過 90 項，1 項 Starlette 測試依賴棄用警告。pytest 預設收集 tests/，排除 workspace 中第三方 llama.cpp 的獨立測試套件。

## 1. 檢查環境與訓練幾何

```bash
.venv/bin/python -m genesis_lite info
bash scripts/test_cuda.sh
bash scripts/train_geometry.sh
```

預設使用 [CUDA 設定](configs/train_cuda.json)，GPU 不可用時明確停止。geometry 使用 FP32，precision 欄位供語言模型等讀取。快速試訓可設 CODEC、FLOW、EPOCHS 三個環境變數，分別控制編解碼、生成及精修訓練。過少輪數可能生成空場，不能拿短跑結果評品質。預設合成集 100 筆，24³，60/20/20，35/60/20 epochs。若有審核過的真實資料，可用 DATA 指向同解析度的 manifest.jsonl 所在目錄，格式見 [G2 資料契約](docs/GEOMETRY_TEACHERS.md)。

腳本會產出 base.pt、expected.pt、訓練報告、evaluation.json、summary.json、ring 下的網格和規則、clay 下的四個灰模視角。下列命令可直接重用已訓練權重。

```bash
run=workspace/geometry-nFgRg3Ge
.venv/bin/python scripts/geometry_report.py workspace/detail-controlled/evaluation.json
dest=$(mktemp -d workspace/edit-XXXXXXXX)
.venv/bin/python -m genesis_lite geometry --deterministic --config configs/train_cuda.json generate --checkpoint "$run/base.pt" --expected workspace/detail-controlled/expected.pt --prompt "hollow vase with curved body and open top" --seed 43 --geometry-steps 32 --refinement-iterations 4 --out "$dest/vase"
.venv/bin/python -m genesis_lite geometry preview --field "$dest/vase/field.npy" --out "$dest/clay"
```

benchmark-ranked 的 --audit 在選擇完成後才比對真值，額外占用 CPU 記憶體與評分時間。seconds 是精修耗時，offline_seconds 是離線評分耗時。每次只暫存一個案例、單一輪數預算的合法候選。summary 的 missed_fscore_cases 統計第二輪拒絕時存在 F-score 高出 0.005 以上之候選的配對數。這是事後診斷，沒有放寬接受條件，也未證明被拒者符合所有需求。詳見 [G2 實施手冊](docs/G2_IMPLEMENTATION_PLAN.md)。

## 2. 語意模型與 LoRA

模型置於 models/qwen3-0.6b 和 models/qwen3-8b。來源各為 Qwen 官方倉庫，snapshot.json 固定來源 revision、檔案大小和雜湊，授權隨各自 LICENSE 保存。下載腳本會檢查已存在的檔案，對中斷的權重分段續傳。同一時間只啟動一份。已完成下載後可離線使用。

```bash
.venv/bin/python scripts/fetch_qwen.py
MODE=supervised bash scripts/train_semantic.sh
MODE=distill bash scripts/train_semantic.sh
```

兩條訓練路徑獨立。supervised 使用程式生成的中英文標註。distill 用 8B 的 4-bit 推理產生結構化答案，與已知標註比對，保留拒絕紀錄。只將通過的 train 答案交給 0.6B 學生 LoRA，val 沿用標註。沒有合格答案就停止。教師與學生在不同程序依序載入。兩者屬 G1 語意，不提供 G2 網格真值。G2 暫用合成資料，影像到 3D 教師沿用獨立環境規劃。

COUNT 預設每個 split 12 筆，EPOCHS 預設 1，ACCUM 預設 4。EVAL=1 會在訓練後另以 test 測 adapter 和 NLL。資料量小只供流程驗證。正式評估應使用新的獨立資料，並事先固定目標、統計單位與切分。不要將 test 餵給教師或用來選參數。

## 3. 在其他環境重建

先準備與裝置相容的 PyTorch，再於專案根目錄建立虛擬環境。下列重建命令假定 PyTorch 已安裝於基底 Python，現有 .venv 不需再建。

```bash
python3 -m venv --system-site-packages .venv
PIP_CONFIG_FILE=/dev/null .venv/bin/python -m pip install -e '.[test,geometry,language,quant,physics,render]' -c configs/training-constraints.txt
```

確定性模式對三線性先驗採三軸矩陣乘法，避免 CUDA 原生反向傳播的不確定性。其他 PyTorch 版本或裝置如缺少確定性核心會報錯，跨硬體仍需以數值容差重驗。記憶體報告是 PyTorch 在個別程序內的峰值，未包含驅動、桌面與其他程序。

## 4. 舊版格式 3 與 Qwen3 實機紀錄

以下為此工作目錄中的實際資料。重訓請使用新目錄，不要覆寫舊的 checkpoint。相同條件生成多次的配對有相依性，分數只作合成資料診斷。

| 階段 | 起始 | 完成 | 範圍 |
|---|---:|---:|---|
| G2 IoU | 0.492894 | 0.637316 | 40 個配對，10 種 prompt × seed 組合 |
| G2 表面 F-score | 0.750815 | 0.840410 | 正規化容差 0.10，有 7 個配對退步 |
| G2 Chamfer | 0.079193 | 0.063835 | 越低越好，40 個通過現有網格檢查 |
| G1 監督式 LoRA 測試 NLL | 0.339734 | 0.230394 | 12 筆合成 test，按答案 token 加權 |

- [確定性幾何訓練](workspace/geometry-nFgRg3Ge/train.log) 使用 112,593 個基底參數和 180,802 個 Expected Field 參數。兩個訓練報告的程序峰值 allocated 分別為 83,578,368 和 155,744,256 bytes。後者在校準前記錄。[評估摘要](workspace/geometry-nFgRg3Ge/summary.json) 與 [逐候選報告](workspace/geometry-nFgRg3Ge/evaluation.json) 顯示每例只接受 1 輪。第二輪 5 組有被拒候選的 F-score 多出 0.005 以上，其中有候選 utility 下降。未證實多輪改善、未見拓撲泛化或真實品質。
- [先前一般模式](workspace/geometry-zZprxNeK/summary.json) 的配對有 40 種輸出 hash，以同權重重跑[確定性評估](workspace/geometry-zZprxNeK/deterministic-summary.json) 後為 10 種。[首次嚴格模式](workspace/geometry-1ArvF5DR/train.log) 因 CUDA trilinear backward 不支援中止，改用等價線性映射後重新訓練。
- [學生 LoRA](workspace/semantic-s33Pfqma/adapter/training.json) 用 12 train、12 val，1 epoch。保留的 [NLL 結果](workspace/semantic-s33Pfqma/nll.json) 可用下列命令重測。同一模型停用和啟用 adapter 各測一次。此實驗沒有使用教師，未測自然語言自由生成準確率。
- [學生模型快照](models/qwen3-0.6b/snapshot.json) 與 [教師模型快照](models/qwen3-8b/snapshot.json) 已核對所有下載權重檔的 SHA-256。權重與工作目錄由 .gitignore 排除。不要把只含程式的封存檔當作已包含這些本地產物。

```bash
USE_TF=0 HF_HUB_OFFLINE=1 .venv/bin/python scripts/verify_adapter.py workspace/semantic-s33Pfqma
```

### 教師輸出蒸餾與回歸

2026-12-15，父程式 v0.10.1，實作 G2 W0/W1、CUDA 環境和 G1 蒸餾連通測試。沒有變更硬目標與世界提交契約。保留原生插值作非確定性模式、舊權重和不開啟 audit 的推理路徑。校準與品質比較仍需獨立資料。

- [完整測試](workspace/cuda-tests.log) 使用 bash scripts/test_cuda.sh，86 passed、0 skipped。含 CUDA、MuJoCo 和 Mitsuba 小型整合。Starlette TestClient 有棄用警告。語言模型另有 torch_dtype、PEFT 版本支援和 greedy 解碼忽略採樣設定的提示。
- 教師試驗取 supervised 的 train 第 2、8 列，val 前 2 列。Qwen3-8B 在 CUDA 以 4-bit NF4 載入，教師輸出完整 Plan。首次兩列都輸出 255 色彩值，[兩列均拒絕](workspace/kd-c5cMQdHa/accepted.rejected.jsonl)。在教師提示明確給定 RGB 範圍、材質語言與獨立關係契約後，[重跑](workspace/kd-c5cMQdHa/teacher2.log) 兩列均通過。未改驗證標準。實際蒸餾為通過標註比對的輸出監督，不涉及 logits 或內部特徵。
- [蒸餾 LoRA](workspace/kd-c5cMQdHa/adapter/training.json) 用上述 2 筆教師輸出、2 筆人工規則產生的驗證標註，1 epoch、accum 2。模型可從本機 adapter 路徑重新載入。未執行完整 12 筆教師批次。單次載入 8B 五個分片約 3–4 分鐘，依磁碟狀況變動。大批次須另計時間和留意可用容量。
- [蒸餾 adapter 重新載入測試](workspace/kd-c5cMQdHa/nll.json) 在相同 12 筆合成 test 的 token 加權 NLL 為 0.339734 → 0.292648。與 supervised 的訓練筆數不同，不能據此比較兩種方法優劣。
