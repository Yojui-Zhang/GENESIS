# P0 幾何細節實驗與架構決策

2026-12-15，MAB-1.1，G2／R02、R03、R05、R14、R15。方法為 METHOD，真實掃描重建 PARTIAL，開放語意造型與活動關節 UNVERIFIED。原始 production 保留為部署基準。

## 決策

先保留整體生成的尺度、比例、內外關係與物件身分。細節用共享鄰域的局部預測，最後在共同座標中檢查整體表面。加入可變長部位圖的順序排在補齊拓撲監督之後。分配更多取樣給手指不要求把手腕切斷。

|情境|建議表示|風險與驗收|
|---|---|---|
|動物的軀幹、四肢、手指|一個身分和骨架圖，部位帶局部座標、父節點、附著區、尺度和可動範圍。共享整體條件，重疊區共同預測連續皮膚與蒙皮權重|量附著位置、接縫法線、相鄰指間空隙、彎曲後體積與穿透。防止平滑融合黏住手指|
|眼球、牙齒、可卸配件、活動鉸鏈|同一資產可引用多張獨立網格，透過關節、接觸和間隙約束裝配|轉動後仍可分離，碰撞代理同步，禁止為追求單一連通塊填死空隙|
|輪廓正確的單體|直接局部細化，保持粗取樣不動|薄壁和消失的孔洞可能已無輸入線索，須交回結構生成階段|
|未知分件、開放曲面|保留來源面、邊界和不確定區，測試稀疏表面表示|無可靠內外時不強制封口，不以封閉 SDF 衡量布料|

借鑑 [ConvONet](https://arxiv.org/abs/2003.04618) 的局部空間特徵、[PartCrafter](https://arxiv.org/abs/2506.05573) 的整體與部件共同生成，以及 [TRELLIS.2](https://github.com/microsoft/TRELLIS.2) 的稀疏 O-Voxel 表面表示。這輪自行實作局部距離殘差，未載入上述模型權重。後續以 [PartNet](https://cs.stanford.edu/~kaichun/partnet/) 評估硬表面分件，需 ShapeNet 註冊，未下載。它也不能提供手腕彎曲真值。生物另需有授權的多姿勢、骨架和蒙皮配對。

## 資料與方法

[Google Scanned Objects](https://research.google/blog/scanned-objects-by-google-research-a-dataset-of-3d-scanned-common-household-items/)，Copyright 2020 Google LLC，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。[逐件出處、修訂與 SHA-256](../configs/gso_pilot.lock.json)。下載 Fuel v1 原始 ZIP，核對 metadata、OBJ、重複 hash、封包完整性。40 件約 378 MiB 含轉換結果。6 件因網格未閉合或繞序不一致排除，詳見 [轉換紀錄](../workspace/p0/gso/conversion.json)。原始檔、貼圖保存在 ZIP，無自動補洞。轉換合併重合頂點、校正整體方向、置中，最長邊縮至 1.6，記錄還原變換。libigl 估計帶符號距離，符號使用快速繞數，接近薄壁仍可能錯。

人工分組後 22 訓練、5 驗證、7 測試。測試包含動物模型、玩偶、耳機。分組與雜湊能排除同標籤家族和完全相同 OBJ，沒有證明跨作者或近似造型隔離。這批已開封，後續調參要另留獨立盲測集。

- 舊評估已有 IoU、表面與法線指標，但兩側各抽 2,048 點互找最近點，預設 F 容差 0.10 相當於本批最長邊 6.25%。薄片或小孔消失對體積 IoU 影響很小。舊分數不能直接和下表比較。
- 從 70³ 真值每三格取樣得 24³ 輸入。新網路三層 3³ 卷積、每格 27 個子取樣，沿各軸去掉末端多出的兩點。殘差上限為半個粗格，遠離表面逐漸歸零。訓練使用窄帶距離和三軸一階差分誤差，隨機換軸及翻轉，僅按驗證損失選權重。這是固定解析度單次修正，未證明反覆套用有效。
- 每物件每方向按面積抽 8,192 點，求到對面三角形的最近距離和面法線夾角。距離除以原件最長邊，雙向合併計 P95，再跨物件等權平均。F 分別以最長邊 0.25%、0.5%、1% 為容差。參考為來源網格，70³ 真值重抽面只作解析度對照。保留退化面計數，不能直接作合格資產。

## 結果與放行決定

[逐件結果](results_p0/full.json)中 net0、net1、net2 對應 seed 17、31、47。舊 ContinuousDetail 33,807 參數，新網路 33,771。兩者各 60 輪，舊版使用原有座標抽樣和名稱文字條件，新版僅輸入粗場。訓練目標、每輪查詢量與增強不同，結果比較整套方法，不能單獨歸因於卷積架構。舊版只測 seed 17。

|方法|雙向平均距離 % ↓|P95 % ↓|F@0.25% ↑|F@0.5% ↑|法線角度 ↓|
|---|---:|---:|---:|---:|---:|
|24³ 二值重算距離|1.104|2.594|.154|.298|27.83°|
|24³ 直接距離|.590|2.259|.457|.656|21.33°|
|三線性插值到 70³|.559|2.171|.479|.691|19.72°|
|既有 ContinuousDetail|.471|1.538|.491|.764|19.11°|
|新模型無相鄰資訊八分塊，seed 17|.383|1.298|.597|.799|17.37°|
|新模型整場，seed 17|.341|1.119|.661|.839|16.34°|
|新模型整場，三種子平均|.333|1.097|.661|.840|16.31°|
|直接使用 70³ 真值重抽面|.091|.333|.915|.976|10.86°|

每個種子的 7 件 F@0.5% 均高於舊版。GTX 1080 Ti 上新模型首輪實驗每個種子 60 輪約 4.0–4.2 秒，PyTorch 峰值配置約 126 MiB，不含驅動與所有程序開銷。這是記憶體內小樣本計時。seed 17 在第 30 輪保存再恢復到 60 輪，與連續訓練同樣選中第 53 輪，最佳參數逐值一致。恢復只驗證本地同環境、同資料。

**反例決定暫不上線。** 用 70³ 真值內部深度小於半個粗格的 3³ 鄰域深度極大點當作薄結構代理，檢查是否仍在預測內部。每件僅 1–21 個點，等權平均舊版 57.8%、新版 52.4%、插值 26.2%。此值受取樣相位與物件形狀影響，不能當真實壁厚。seed 17 在獅子、鯊魚和恐龍各多出一塊，兩副耳機的 Euler 特徵從來源 0 變為 2。70³ 真值重抽面本身在恐龍上也出現極小三角形，且未保全所有拓撲。禁止改用較寬容差掩蓋問題。

**分塊實驗的邊界。** 固定 seed 17 權重、輸入、輸出點數與全域插值基底，把卷積輸入切成八塊。距中央切面半個粗格內的來源點到預測面距離由整場 .426% 增至 .518%。各塊多讀三格鄰域，裁掉重疊再組裝，7 件場值最大差為 0，代價是處理 8×15³ 而非 24³ 個卷積位置。此處分塊是記憶體策略，未測獨立肢體生成或語意分件。

**原生部署。** [四提示實測](results_p0/native.jsonl)使用舊 production 的文字生成與精修接上 seed 17。CPU C++/ONNX，256 像素，單次端到端約 223–276 ms，基準 172–211 ms，詳細版峰值 RSS 約 42–43 MiB。三例接受，與同粗場的 PyTorch 預測最大誤差低於 3.6×10⁻⁷，符號差 0。圓環抽面遇到退化面，僅對抽面副本的兩個近零取樣保號調整至 10⁻⁵，記入報告。英文四足物從兩塊裂成三塊，見[攔截前](results_p0/unguarded.jsonl)。現依每連通塊的 Euler 特徵排序比較，抽面失敗或拓撲改變回退，保留原 24³ 場並記錄 surface_rejected。讀取端必須看 field_resolution。這只能防部分退化，既有斷裂、錯誤部位、自交和語意仍可能通過。新版不支援 lock，會明確拒絕，需區域鎖定時使用原部署。四例沒有配對真值，不能宣稱文字造型品質提升。[GPU 測試](results_p0/alltests.log)與[舊部署回歸](results_p0/legacy.log)另列。

## 下一階段依序實施

1. **先補輸入資訊。** 另取未開封來源，按形態近似、衍生版本分組。保留網格、尖銳邊、開放面和薄殼。以射線找對向交點量壁厚，記錄法線、邊界、孔道與多角度深度。比較粗場、粗場＋多視角、稀疏表面格，分開評估單張、文字和完整掃描。若粗場的同一離散值可對應有孔和無孔兩個真值，優先補條件或生成多個可驗證候選。
2. **把形狀變更與表面精修分開。** 結構階段允許提案補件、開孔或重接，逐件驗證預期關係。表面階段保護鎖定區與非目標部位。加入退化、缺件、斷裂、黏連配對，測真實生成粗場的誤差分布。固定 seed、checkpoint、初始場比較 0/1/2/4/8 輪，分開量最佳候選、實選和回退，推理端禁止使用真值挑選。
3. **再測語意部位。** 同來源、相同總參數和查詢預算對照整物、獨立部位再拼接、共享整體條件與附著區的聯合生成。保留活動部件、連續皮膚兩組，分開報告裝配距離、間隙、接縫法線、動態穿透、薄壁、拓撲與成本。部位標籤若由真值提供須獨立列為上限實驗。
4. **放行。** 先預註冊盲測與不劣界限。需在新來源與真實生成輸入上重現表面改善，薄壁、拓撲、鎖定與關節各自通過，再考慮 12–36 小時長訓。若只有重建改善，優先重做結構表示與條件模型。暫不替換現行 production。

## 本機使用

從根目錄執行。既有權重與資料可直接使用。首次重建環境需安裝專案 geometry、deployment 額外依賴及原生建置工具。以下範例建立獨立輸出，保留原部署。

```bash
build/runtime/bin/genesis-run workspace/p0/deploy "round ring with a central hole" \
  "workspace/p0/ring-$(date +%s)" --iterations 4 --size 512
```

完整重跑，下載器會檢查既有 ZIP 並重用。只有缺少衍生資料時才需重跑 prepare，會重新寫入 gso 下的衍生檔。若只需續訓，對同一新訓練目錄加 --resume 且提高 --epochs 總數，使用 last.pt。首次試驗的 s17 等僅有 best.pt，可續訓版本在 workspace/p0/resume。

```bash
set -e
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
py=.venv/bin/python
"$py" scripts/fetch_gso.py
"$py" scripts/prepare_gso.py
run=$(mktemp -d workspace/p0/run-XXXXXXXX)
echo "$run"
for seed in 17 31 47; do
  "$py" scripts/train_surface.py --out "$run/s$seed" --seed "$seed" --epochs 60
done
.venv/bin/genesis-geometry train-detail --data workspace/p0/gso/70 --out "$run/continuous.pt" \
  --coarse 24 --fine 70 --width 118 --epochs 60 --points 8192 --seed 17
"$py" scripts/evaluate_surface.py --out "$run/results.json" --continuous "$run/continuous.pt" \
  "$run"/s{17,31,47}/best.pt
prod=workspace/production-wtjButX4
bash scripts/build_runtime.sh
"$py" scripts/export_native.py --production "$prod/train/production.pt" \
  --surface-detail "$run/s17/best.pt" --out "$run/deploy"
"$py" scripts/verify_surface_native.py "$prod/deploy" "$run/deploy" "$run/s17/best.pt"
bash scripts/test_runtime.sh "$prod"
bash scripts/test_cuda.sh
```
