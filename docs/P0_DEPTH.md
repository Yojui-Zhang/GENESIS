# P0 第二階段｜稀疏查詢與六面深度重建

depth-v1 · 2026-12-15 · 父基線 MAB-1.1、Lite v0.10.1、[SurfaceDetail](P0_SURFACE.md) · 核准範圍 G2／M1、M2 共用幾何資產／R02、R03、R13、R14、R15。工作目錄 p1 表示第二次實驗，優先級仍是 P0。

[開啟本機灰模比較頁](../workspace/p1/hybrid/index.html)可選 17 個物件、四種方法、四個角度及 OBJ。頁面直接讀取旁邊的本機圖片，需保留目錄結構。顯示場重建分數和實際 OBJ 拓撲，交付網格的獨立表面分數見[逐件 OBJ 評估](results_depth/obj.json)。

## ADR 與 IDEA-G2-DEPTH-01

**決策**　有精確六面正交深度且重視結構時，優先試用 --keep-hull。保留原始粗場、純幾何包絡、神經候選供比較。所有新網格均為實驗候選，不自動提交世界，不變更 production。沒有觀測時沿用原生成器。未用同一生成物自行產生六張圖來宣稱獲得原本不存在的資訊。

**缺陷與假設**　24³ 的同號取樣間可能穿過整片薄壁。70³ 學習式插值無法唯一決定這些區間的內外。假設首個交點可約束空間，局部網路可修正射線距離與實際表面距離的差。比較直接深度包絡、學習距離、觀測補點，以及固定包絡內外再預測距離。替代路線是多交點、局部自適應網格或開放曲面。成本為取得校準深度及額外抽面，風險是遮擋填實與薄壁破碎。

**資料**　教師是既有 22 件訓練與 5 件驗證掃描的三角面距離，每物件抽 32,768 個稀疏查詢。六面首交點由三角形投影取得，粗場由來源 24³ SDF 經凍結的 s17 SurfaceDetail 得到。推理模型沒有拿到完整網格，但有額外精確深度和配對粗場。校準誤差、真實感測雜訊、單張圖、純文字生成皆未驗證。這一輪也沒有訓練多輪自主修改策略。

[新增 18 件 GSO 來源與授權](../configs/gso_shells.lock.json)沿用 Google Scanned Objects，© 2020 Google LLC，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。保留 ZIP、轉換變換與來源 hash。茶壺因面向或閉合異常[排除](results_depth/convert.log)，其餘 17 件依 ID 及原始 OBJ 雜湊與訓練資料隔離，未主張跨作者或形態完全隔離。後兩種策略在看過初輪結果後加入，屬探索性比較。這批不可再作下一次盲測。

## 結果與限制

以下為[逐件網格](results_depth/obj.json)雙向各 8,192 個取樣點對來源三角形，對 17 件等權平均。F 容差與距離百分比均相對來源最長邊。最後一欄只檢查封閉、面向一致、連通塊數與總 Euler 特徵，不能保證每個孔洞的位置或語意正確。所有模型比較採固定 seed 17。

|原生 OBJ|F@0.5% ↑|平均距離 % ↓|P95 % ↓|法線角 ↓|拓撲檢查相符|
|---|---:|---:|---:|---:|---:|
|六面包絡|85.87%|.372|1.445|19.54°|10/17|
|學習式距離|96.16%|.142|.547|11.81°|6/17|
|學習式＋薄壁補點|97.53%|.110|.385|11.18°|6/17|
|學習式＋固定包絡內外|94.30%|.243|1.232|14.07°|10/17|

三種學習式方案在 17 件上的 OBJ F 均高於包絡。固定內外方案在每個取樣點都與幾何包絡同號，每件 OBJ 的逐塊 Euler 清單也相同。它保留了錯誤的包絡結構，無法修好看不見的孔。補點方案嘗試在觀測支持半格內補回消失薄壁，Target Basket 連通塊從 1 增為 10，故不作預設。薄蛋糕模補點從 77 塊變一塊，Euler 卻由 −150 變成 −692，真值為 2，說明單看連通性也會誤判。

**另一套場評估**　用相同 skimage 抽面比較新測試集，70³ 先驗 F@0.5% 67.27%，139³ 包絡 85.40%，神經修正三個種子 96.06%、96.01%、96.21%。[三種子資料](results_depth/three_seeds.json)與[最終策略](results_depth/results.json)分列。先驗與後者輸入、解析度均不同，增益不能全部歸給網路。skimage 與原生 VTK 處理歧義格及極小面積的方式不同，場分數、連通塊和 OBJ 不混用。

**壁厚檢查**　從每件原始表面抽 8,192 點沿法線向內取第一對向交點，篩選厚度介於 1/69 和 2/23，兩面法線點積小於 −0.75，並核對中點及兩側外移 1/69 的符號。預測須同時保有中點實體和兩側空間。共 55,299 條有效探針、15 件有量測，2 件無量測、1 件僅有一條。按有量測的物件平均，先驗 55.74%，包絡 72.10%，神經 88.26%，補點 89.02%，固定內外 80.54%。若另排除不足 100 條者，14 件分別為 59.72%、77.25%、94.56%、95.38%、86.29%。未涵蓋比一格更薄的牆面，與上輪局部極值代理不可直接比較。

**實機**　GTX 1080 Ti、PyTorch 2.7.1+cu126，4,481 個新參數，720,896 訓練與 163,840 驗證查詢。seed 17／31／47 各 32 輪，按驗證 loss 選 30／29／32 輪，訓練迴圈約 8.1–8.3 秒，PyTorch 峰值配置約 120 MiB。CPU C++ 每例平均查詢 11.15% 格點，峰值 738,752 點，8192 點一批。仍全域掃描及配置 139³ 輸出。四個評測進程並行時，包絡、神經、補點、固定內外的單例中位時間約 401、479、518、463 ms，含抽面、OBJ 和四角度預覽，峰值 RSS 約 82–94 MiB，未計入觀測、先驗或評估成本。未驗證整體記憶體相對其他表示的優勢。

## 使用及資料契約

已有本機資料可從專案根目錄直接啟動 C++，不需 Python 或 CUDA。

```bash
case_dir=workspace/p1/hybrid/ACE_Coffee_Mug_Kristen_16_oz_cup
build/runtime/bin/genesis-depth "$case_dir/prior.f32" "$case_dir/depth.f32" \
    workspace/p1/s17 "workspace/p1/demo-$(date +%s)" 1000000 --keep-hull
```

- 先驗是正規化立方體 [−1,1] 上 70³ 的 float32、C 排序 xyz、負內正外，與深度必須共用座標及尺度。深度為 6×139×139 float32，軸順序 x、y、z，各自取其餘兩軸循環排序 yz、zx、xy。每對存最小交點座標及負的最大交點座標，空射線兩值皆為 2。僅支援完整、已對齊且無邊界交點的正交觀測。二進位檔為本機小端格式。genesis-raster 可從每面 3×3 float32 三角形產生上述深度，僅供建立觀測。
- 第三參數可為 hull、features 或 depth-v1 模型目錄。features 產出每行 11 個 float32，首欄為扁平索引，其後是粗場距離及三軸排序後的中心射線偏移、相鄰最小偏移、兩端間距，皆按格距正規化並裁切。查詢包含先驗五格窄帶、包絡兩格窄帶或內外不一致的格點。模型以距離平滑 L1 加符號損失學習，近表面加權。固定包絡策略只改變符號相反的預測。--wall-support 與 --keep-hull 互斥，均為實驗選項。輸出是近表面隱式場，遠處距離不可充當精確物理測距。
- 新輸出目錄包含 field.f32、report.json、mesh.obj、四張 PNG。抽面副本會保號抬高接近零的幅度至 10⁻⁵。抽面失敗回傳 2，僅保留診斷場及報告，禁止提交。輸入、雜湊、預算或其他錯誤回傳 1。無區域鎖、骨架與世界提交支援，回退用原 genesis-run。
- 既有抽面器在首次 68 例均因非流形或開邊被拒，保留[失敗記錄](results_depth/rejected.json)。新路徑使用 vtkFlyingEdges3D，共用邊索引，舊路徑仍用 vtkMarchingCubes。最終 68 例 OBJ 全部封閉且面向一致。[原生核對](results_depth/verify.log)在一件杯子 367,416 個查詢點驗證 PyTorch／ONNX 最大誤差 3.73×10⁻⁸，符號差零，並測試損壞模型、錯誤長度、NaN、預算、非法策略。舊部署[回歸](results_depth/legacy.log)及[前版比較](results_depth/previous.jsonl)通過。

## 重現

沿用上一輪虛擬環境及 workspace/p0/gso、workspace/p0/s17/best.pt，缺少時先按[第一階段](P0_SURFACE.md)重建，將 PRIOR 指向相符的權重。下載核對已鎖定的來源。prepare 只在缺少衍生資料時執行。

```bash
set -e
unset PYTHONPATH
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
py=.venv/bin/python
bash scripts/build_runtime.sh
"$py" scripts/fetch_gso.py --shells
test -f workspace/p1/gso/conversion.json || "$py" scripts/prepare_gso.py --shells
run=$(mktemp -d workspace/p1/run-XXXXXXXX)
echo "$run"
"$py" scripts/depth_data.py "$run/train"
for seed in 17 31 47; do
  "$py" scripts/train_depth.py "$run/train" "$run/s$seed" --seed "$seed"
done
"$py" scripts/evaluate_depth.py "$run/compare" "$run"/s{17,31,47} --workers 4
"$py" scripts/score_depth_obj.py "$run/compare"
"$py" scripts/depth_gallery.py "$run/compare"
"$py" scripts/verify_depth.py "$run/s17" "$run/compare/ACE_Coffee_Mug_Kristen_16_oz_cup"
bash scripts/test_runtime.sh workspace/production-wtjButX4
HF_HUB_OFFLINE=1 bash scripts/test_cuda.sh
```

## 交接與退出條件

程式變更涵蓋 scripts/fetch_gso.py、prepare_gso.py、depth_data.py、train_depth.py、evaluate_depth.py、score_depth_obj.py、verify_depth.py、depth_gallery.py，native/runtime 的 CMake、network.hpp、inference.cpp、runtime.hpp、surface.cpp、depth.cpp、raster_depth.cpp，以及 configs/gso_shells*、tests/test_depth_training.py。測試結果見[GPU 日誌](results_depth/alltests.log)。模型、原始資料和灰模僅留本機。比較頁已檢查全部選項對應的本機連結，未做跨瀏覽器驗收。

**下一步**　保留稀疏查詢與固定內外作對照。改以同一粗格內多交點或局部細分處理亞格薄壁，針對遮擋區和把手加入保留視角的深度誤差、孔道及局部自交檢查。另建未見來源，分開核對有噪音／缺視角、純生成與精確觀測。候選必須在新資料同時維持孔洞、連通、薄壁、表面及資源表現，才考慮導入自主多輪精修。若需精確深度才能改善，就限定為重建工具，繼續研發無配對幾何先驗。暫不啟動全系統長訓。
