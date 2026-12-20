# 四域訓練與 C++ 部署

本頁記錄既有四域基準。封裝的 checkpoint 不證明 [AL-1.3](ARCHITECTURE_LOCK.md) 方案 G 共享學習或跨尺度部署通過。

在專案根目錄執行。已測機器為 Linux x86-64、GTX 1080 Ti、Python 3.12、PyTorch 2.7.1+cu126。可直接開一般終端機，不需要先 activate。腳本會選擇專案 .venv/bin/python，移除繼承的 PYTHONPATH，預設使用 configs/train_cuda.json 的 cuda:0。CUDA 不可用會停止。編譯 C++ 和執行本版部署程式都不需要 CUDA。重建環境時在既有訓練依賴外另裝 .[deployment]。

## 訓練與資料

```bash
bash scripts/train_all.sh
```

預設跑合成示範。每次建立新的 workspace/production-*，首行印出路徑。用此次已驗證過的 Qwen4 輸出混合既有人工規格程式生成標註，可改跑下列指令。

```bash
bash scripts/train_all.sh \
  --scenes workspace/semantic-s33Pfqma/sft.jsonl \
  --distilled workspace/kd-qwen4/accepted.jsonl \
  --student models/qwen3-0.6b
```

既有實跑目錄 [production-wtjButX4](../workspace/production-wtjButX4/)。混合器依 prompt 與 world 去重，相同題目由已驗證教師列取代相同標註。衝突標註、跨 split family、test 和未通過 curated 的教師列均拒絕。這次訓練 11 筆普通、1 筆教師，另 12 筆驗證。兩種來源同批資料集參與 LoRA 訓練，教師不用和學生同時佔 GPU。教師只提供 G1 場景輸出監督。要重新生成教師資料可使用 [舊版手冊的離線蒸餾入口](../TRAINING.md)，另選新的輸出路徑。

| 訓練選項 | 契約與實際能力 |
|---|---|
| --geometry DIR | 24³ SDF、manifest.jsonl，採用原有 G2 格式。可在同一份 manifest 列出授權網格和三維教師輸出，記錄來源、revision、license、SHA-256 及切分。先按原物件、近似資產及教師輸入隔離，避免跨集。現有公開小樣本可指定 workspace/public/fields24 |
| --materials DIR | materials.jsonl、ranking.jsonl 及相對路徑貼圖，格式見實跑 train/materials。材質與排序共享 WorldEncoder，生成 32² 八通道貼圖。沒有提供此參數時使用 48 筆程序材質 |
| --tracks FILE | 每行 JSON 含 prompt、phase、motion、camera、source、license、split。見 [實例](../workspace/production-wtjButX4/train/tracks.jsonl)。phase 為 0 到 1，motion 為 XYZ 根位移，camera 為水平轉角、仰角和正交縮放距離。前兩項用弧度。可混合有來源的教師與真值軌跡，真實資料應按片段分組切分。示範僅測已見片段的時間插值 |
| --scenes FILE --distilled FILE --student DIR | 三者一起指定時加訓場景語意 LoRA，學生主權重另置於 DIR。若不指定則跳過該額外階段 |
| --codec 35 --flow 60 --refine 20 --appearance 12 --timeline 300 | 預設訓練輪數。精修兩階段各 20 輪。時間模型的位移與攝影機兩個輸出頭共同訓練。其餘領域分階段更新 |

[訓練紀錄](../workspace/production-wtjButX4/run.log) 包含每一階段驗證值。動作和相機的示範插值 MSE 為 0.000183 和 0.000510，只有 3 種物件動作與 3 種鏡頭運動的組合。語意驗證 NLL 0.1721，未驗證自由提示詞正確率。不可據此判定自然運動、劇情理解或真實畫質。

## 單檔與部署

train/production.pt 是一份版本化的推理權重集合。內含 base、expected、material 的原始 checkpoint bytes、timeline.state、資料雜湊和可選的語意 adapter 檔案 bytes。各領域沒有共同端到端反向傳播，不含優化器、外部語言模型主權重或教師。訓練結束會自動產生 deploy。只保留 production.pt 時可由訓練端重建部署資料夾。

```bash
run=workspace/production-wtjButX4
.venv/bin/python scripts/export_native.py --production "$run/train/production.pt" --out "$run/reexport"
```

部署端只要 build/runtime、deploy 及系統動態函式庫。訓練或匯出才需要 Python，部署執行檔不讀取 pickle。deploy 含 manifest 及 5 個 ONNX 圖，批次固定為 1，權重 SHA-256 在載入時核對。G1 語意 LoRA 目前留在訓練端，未接入 C++。本版僅處理單一物件的生成、模型空間材質取樣與多鏡頭預覽。世界持久化、物理、情緒、完整語言規劃及既有編輯器仍在 Python 路徑。

```bash
bash scripts/build_runtime.sh
run=workspace/production-wtjButX4
out=$(mktemp -d workspace/show-XXXXXXXX)
build/runtime/bin/genesis-run "$run/deploy" 'four legged creature with head and tail' "$out/shots" \
  --seed 42 --steps 32 --iterations 4 --material 'matte ceramic' --story configs/native_shots.json --size 640
ffmpeg -loglevel error -framerate 15 -i "$out/shots/frame_%04d.png" -c:v libx264 -pix_fmt yuv420p "$out/preview.mp4"
```

編譯需要 C++17、CMake、OpenSSL、ICU、libsodium、libpng、jsoncpp、VTK 開發庫，本機實測 VTK 7.1。腳本下載並核對 ONNX Runtime CPU 1.20.1。只在建置原生執行檔時需要執行一次。既有原生 mesh 函式庫可繼續單獨建置。

省略 --story 可用 --views 4 靜態出圖。單一鏡頭用 --action 'rise orbit' --frames 24。示範提示由 rise、slide 或 stay 搭配 orbit、push 或 wide。--story 的 JSON 陣列明確指定每一鏡提示和幀數，跨鏡保留前一鏡最後位移。切點由使用者提供，模型預測鏡內軌跡。--heun 可改用二階積分，--lock 接受與場相同順序、每格 1 byte 的遮罩，非零鎖定。輸出需用新目錄。field.f32 按 XYZ 順序、最後一軸連續。material.f32 為 8×32×32，依序為線性 RGB、粗糙、金屬、編碼法線 XYZ。均為小端 float32。預覽使用網格法線、前五通道及簡化光照，未使用法線貼圖，不代表正式 PBR 品質。

## 測試與效能

```bash
bash scripts/test_runtime.sh workspace/production-wtjButX4
bash scripts/bench_runtime.sh workspace/production-wtjButX4
bash scripts/test_cuda.sh
```

[數值與整合測試](../workspace/native-check.log) 涵蓋中英文、0/2/4/8 輪、四組場、材質與鏡頭。和 Python CPU 相比，內外判斷完全相同、各輪接受結果相同，三種最大誤差均小於 1e-6。另檢查 Heun 全鎖定、跨鏡連續、拒絕被改動的部署檔。VTK Marching Cubes 與原本 skimage 在歧義網格上可能選不同三角面；未保證逐面、逐像素相同。

[三次獨立啟動測量](../workspace/bench-native-tMLnFwmn/measurements.txt) 使用 /usr/bin/time，固定 ring、兩個 CPU 執行緒、seed 42、32 步、4 輪精修。Python CLI 輸出幾何與規則，中位 3.83 秒、547856 KiB RSS。C++ 輸出幾何、材質和四張 192² 圖，中位 0.20 秒、38760 KiB。兩者輸出集合有差異，數字包含載入及磁碟時間，未比較長駐模式或 GPU 吞吐量。[回歸套件](../workspace/production-wtjButX4/test.log) 93 項通過。實際畫面見 [雙鏡頭預覽](../workspace/native-shots/preview.mp4)。

## Strata 相容性

[Niko1221/Strata v0.2.31](https://github.com/Niko1221/Strata/releases/tag/v0.2.31) 的 Control、CUDA 12 一般引擎和 Qwen4 專用元件已放入 workspace/strata，核對官方 SHA-256。專用元件 0.1.79 支援 sm_61，但其 manifest 列出最低 NVIDIA 驅動 575.51，本機為 535.183.01。系統 glibc 2.31 不足，測試時只在 workspace/strata/sysroot 解開相依庫。未變更作業系統或驅動。

已從原始 NU-IQ2_XS GGUF 轉出 40 層 trunk40.gguf。官方 iq_pack.py 在第 11 層拒絕 [gate/up 不同型別](../workspace/strata/pack.log)，11、23、24、28、29、30、31、33、35、36、37 層存在此問題。另有 544 寬的 shared expert 需要查驗。引擎可偵測 PCIe，因無 native_experts.txt 退至不支援本 CPU 的路徑，[未能產生 token](../workspace/strata/probe2.log)。未降低檢查標準，未替換原始教師或聲稱加速。Strata 測試資料與轉檔約佔 17 GiB。重新封裝用 scripts/prepare_strata.py --convert，會重寫衍生檔；現有版本不建議重跑。

保留 llama.cpp 為可用預設。若另有相容的本機 Strata OpenAI API，可用下式指定已啟動的服務，模型 ID 要符合 /v1/models。已做模擬接口測試，尚無真實 Strata 端到端驗證。

```bash
QWEN_BACKEND=strata STRATA_PORT=8095 STRATA_MODEL=genesis-q4-uncensored-iq2-xs \
  bash scripts/distill_qwen4.sh workspace/kd-c5cMQdHa/train.jsonl workspace/strata-labels.jsonl
```
