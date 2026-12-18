# G2 架構決策與實驗順序

> 唯一現行架構與路線見 [AL-1.0](ARCHITECTURE_LOCK.md)。下文衝突處已棄用（Deprecated），只供歷史追溯。

2026-12-18 起，基於 [cd13e17](https://github.com/Yojui-Zhang/GENESIS/tree/cd13e17)。M1 / M2、R02–05、R09–15。Gemini 的 v2 藍圖用於提出對照假設，無發版或改動硬目標。現有 [分層幾何](P0_LAYERS_PROTOCOL.md) 與 [服飾](P0_WEARABLES_PROTOCOL.md) 協議繼續有效。

## ADR-G2-21　先隔離形狀資訊在哪一步丟失

1. **壓縮與解碼**。同一真實形狀先編再解，測細柱、把手、孔、薄層、接縫及缺件。這給出該表示在有參照條件下的重建能力。若解碼器都無法保留，先改表示或監督。
2. **自由生成**。只給中英文或圖像，另測新形狀、多樣性、語意和近鄰複製。若重建好而生成差，分離文字特徵、取樣和生成先驗。資料只用於學習和離線評分。
3. **局部修正與實際可用性**。看每輪是否改善、原本正確處是否漂移。保留共同整體形狀，以可動關節、材料界面、可換服裝或有顯著局部誤差為分區依據。對照等成本整件、分件及混合。接縫、對位、自交、封閉、鎖定和姿態區間穿模須另過。骨架允許控制，[Tripo 的綁骨介面](https://developers.tripo3d.com/en/docs/animations-rig) 並未給出全程無穿模保證。
4. **升級**。先用驗證集看機制，再固定程式、權重、種子和判準開封。對強基準的灰模人評和相同條件比較依 [W03](P0_WEARABLES_PROTOCOL.md)。G2 未獨立達標時維持 P0，暫不擴到自主策略或長時間聯訓。

## IDEA-G2-21　全域壓縮與空間向量對照

- 原 [ShapeCodec](../genesis_lite/gre/layers/global_forms.py) 將 64³ 有號場壓成 192 維，局部資訊全經全連接層。原流模型已做直線插值與速度目標，參考 [Rectified Flow](https://arxiv.org/abs/2209.03003)。保留原權重作控制，生成與精修步數分開計。
- 借鑑 [3DShape2VecSet](https://arxiv.org/abs/2301.11445)，先自研有空間位置的向量組，在 4³ 個區域各保留 3 維，以共享局部網路解碼。這是固定錨點的低成本對照。原論文的無序點集、交叉注意力、額外 token、曲面查詢與適應性採樣分開測。更多 token 仍需支付注意力與解碼成本。
- 固定 [NJC Household](https://huggingface.co/datasets/leejason2025/njc-household) 的 clean 訓練 241 件、驗證 36 件、64³ 監督、192 維、280 輪、batch 16、seed 17，原 codec 為 cleancodec17。第一輪保持場損失、增強和選權重方式相同，列出參數及時間。另可比較增加頻寬、斜率或多尺度解碼，另列預算。驗證集採原始三角面比候選，另列原始取樣場直接抽面作解析度對照。與舊版文字題目獨立。
- 正式開封前另鎖定候選，54 件未見物件與 39 件未見類別分開報。每方向 8192 點到面、F@0.25/0.5/1%、P95、法線、八個斜角、連通數與 Euler、CGAL 自交和非流形。失敗留分母，失敗 F 計零。候選距離須相對減少 ≥5%，按物件配對重抽一萬次 95% 區間排除 0，F@0.5 提升，法線、合法率及結構符合率不退步。另以 31、47 重訓確認方向。未過則保留原預設，診斷資訊丟失處，禁止靠加厚遮掩孔或斷件。重建成功仍須獨立通過生成。
- 文字改進比較雜湊、預訓練多語表徵與只用訓練資料中心化。使用反義編輯、名詞恆等、未見改寫與組合測試。[open_solved_jepa](https://github.com/vanwayplus/open_solved_jepa) 是非官方參考，靜態名詞不預設採用動作差向量。已開封題庫只作回歸。

### 驗證集開發

固定預算改用 4³ 區域後，36 件平均表面誤差從 1.827% 降至 1.368%，F@0.5% 從 .317 提升至 .410。單一連通體從 12 降至 11，第一件高腳椅仍有 9 個碎片。下一組允許更大的暫存表示，8³ 區域各含 1 個距離均值與 11 個局部特徵，6,144 個數為原來的 32 倍。相同場損失、資料、選權重準則和訓練輪數，模型、噪聲幅度與計算量不同。另於實際文字生成中對照 8³ 條件流，精細重建和語意需要分開驗收。

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUBLAS_WORKSPACE_CONFIG=:4096:8
args=(--fine workspace/p2/fields64 --subset clean --epochs 280 --batch 16 --seed 17)
.venv/bin/python scripts/train_forms.py workspace/p2/form_data workspace/p4/regions17 "${args[@]}" --regions
.venv/bin/python scripts/train_forms.py workspace/p2/form_data workspace/p4/patches17 "${args[@]}" --patches
.venv/bin/python scripts/probe_codec.py workspace/p4/val_regions --base workspace/p2/metric/cleancodec17/best.pt --candidate workspace/p4/regions17/best.pt
.venv/bin/python scripts/probe_codec.py workspace/p4/val_patches --base workspace/p2/metric/cleancodec17/best.pt --candidate workspace/p4/patches17/best.pt
```

## ADR-G2-22　局部細節與資源

* [現行原生場](../native/runtime/sparse_cells.hpp) 已用粗場窄帶、共用面及局部 7³ 點。每軸細格點數為 6(n−1)+1。粗場、索引仍為立方，活躍區成本取決於表面積、帶寬和結構。固定格寬的平滑表面可接近平方，多層薄件可能逼近立方。測 139、259、517 的實際覆蓋、遺漏、鎖區漂移、耗時和記憶體。解析度標號不能代表可分辨細節。
* [SparseFlex](https://arxiv.org/abs/2503.21732)、[Filigree3D](https://arxiv.org/abs/2609.34900) 值得參考稀疏表示與局部計算。[FlexiCubes](https://arxiv.org/abs/2308.05371) 需要額外可學習量或優化，先以相同場檢查抽面造成的錯誤。失敗來自粗場漏檢時，改進覆蓋或引入射線多交點。Eikonal 偏差用於可信區帶內的診斷，排除截斷與多值梯度，服裝 UDF 不能直接當實體內外號。鎖區、幾何合法與碰撞驗收獨立於神經分數。
* 保留 PyTorch 訓練、C++17 / ONNX Runtime 執行。GTX 1080 Ti 為 SM 6.1，[TensorRT 11.5](https://docs.nvidia.com/deeplearning/tensorrt/latest/getting-started/support-matrix.html) 的 SM 7.5 門檻排除此卡。維持現有 CUDA 環境。[按批串流與續訓](GARMENT_DATA.md) 已驗證一條管線。大型分片、8-bit AdamW 及圖捕捉須先確認瓶頸並量實際總資源。擴充 [TRELLIS 資料來源](https://github.com/microsoft/TRELLIS/blob/main/DATASET.md) 或 [Objaverse-XL](https://github.com/allenai/objaverse-xl) 時逐件核授權、雜湊、來源重複及家族隔離。

## 後續接口，依 G2 結果啟動

| 範圍 | 取捨與放行條件 |
|---|---|
| G1、參考圖 | [VGGT](https://github.com/facebookresearch/vggt) 可比較相機與深度估計。先校正軸向、尺度與不確定區域，測留出視角。分開自由 RGB、校準灰模與真深度。 |
| G3 | [LaFiTe](https://arxiv.org/abs/2512.04786) 提供顏色場參考。粗糙、金屬、法線仍需各自真值，可對照 [Hunyuan3D 2.1](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1) 的 PBR 路線。固定幾何比重打光、近景和時間一致，預覽與終局渲染分開。 |
| G4 | [CoACD](https://github.com/SarahWeiii/CoACD) 代理可能封住空隙，[UniRig](https://github.com/VAST-AI-Research/UniRig) 骨架與權重另驗。檢查掃掠區間、視覺表面、質量慣性、關節、接觸及時間步。[MuJoCo 軟接觸](https://mujoco.readthedocs.io/en/stable/computation/index.html) 仍需量穿透。靜態資產不得直接開啟動態。 |
| G5 | [INTACT](https://arxiv.org/abs/2607.26056)、[H-JEPA](https://arxiv.org/abs/2610.06805)、[Roll-JEPA](https://github.com/teee000/Roll-JEPA) 只列策略對照，分開估算編碼、決策、求解和記憶。以總綱兩動物反事實、離屏因果與重播測自主性。1–5 ms、85% 和 20M 都待本機驗證。 |
| 世界與發版 | 延用唯一提交者、revision 與子資產摘要，保留控制、資料許可、鎖區及拒絕歷史。先做可讀舊版的增量契約，拒絕再建第二份可任意改寫的世界真值。單一 checkpoint 與跨專家共同表徵收益分開驗證。 |

## 2b58a1f 實測與交接

2026-12-18，父基線 7ba015a，G2 / R02、R09、R13–15。[完整分項、摘要與校驗碼](results_layers/codec_val.json) 只涵蓋 seed 17 的開發集。來源為 notjustchairs.ai 的 [Household Objects: Verified 3D](https://huggingface.co/datasets/leejason2025/njc-household)，CC BY 4.0，經正規化、重取樣與網格重建。未使用 test 或 unseen 選模型。

| 36 件有參照重建 | 距離 % | F@0.5% | 法線 ° | 單連通 | 拓撲符合 |
|---|---:|---:|---:|---:|---:|
| 全域 192 維 | 1.827 | .317 | 41.06 | 12 | 6 |
| 4³ × 3 | 1.368 | .410 | 37.22 | 11 | 8 |
| 8³ × 12 | .762 | .700 | 25.27 | 14 | 8 |
| 8³ × 12 加局部斜率 | .339 | .813 | 16.79 | 29 | 18 |
| 8³ × 12 整體加厚半格 | 1.022 | .067 | 14.36 | 32 | 20 |
| 64³ 取樣直接抽面 | .356 | .872 | 15.74 | 24 | 13 |

8³ 編解碼器 657,995 參數，280 輪 211 秒，峰值 731 MB。33/36 距離改善，相對全域差 −1.065 百分點，配對 95% 區間 [−1.417, −.724]。九個偏移實驗為探索性，選 slope0 減去 0.35 格乘以 clamp((0.95−梯度長度)/0.6,0,1)，僅用於未鎖定的 patch-flow-v1，不和整體偏移並用。首件高腳椅從 10 個連通件降到 1，F@0.5% 從 .185 提高到 .910。局部修正仍可能誤封真孔。第一次對照期間重新建置造成摘要改變，已廢棄並固定程式完整重跑。離線重建先封外框，文字執行端在偏移後封外框，跨端偏移對照取距離外框兩格以上的內部。

| 36 題繁中自由生成，無後續精修 | 單連通 | 四視角 CLIP top-1 |
|---|---:|---:|
| 全域，無偏移 / 整體 1 格 | 16 / 30 | 18 / 18 |
| 8³，無偏移 / 整體 1 格 | 16 / 28 | 12 / 10 |
| 8³，局部斜率 | 25 | 13 |

均合法。固定 dev、16 步、guidance 1.5、兩種子 13/27，以 trial_forms.py 和 score_forms.py 評分。新流模型 320 輪、batch 16，舊版 1800 輪、batch 64，訓練預算不同。語意回歸未過，保留舊版 clean 部署。C++ 測「桌上花瓶」seed 43 時瓶身破洞，兩輪細節候選未過拓撲保護，回到 original64。材質與 3 幀動作渲染已執行。後續先比較多尺度條件流與跨區聯繫，再看未見類別與三種子。不得以重建成績替代自主生成。

```bash
# 沿用本文上方環境與已訓練的基準權重，使用未存在的輸出目錄
.venv/bin/python scripts/probe_codec.py workspace/p4/val_stable --base workspace/p2/metric/cleancodec17/best.pt --candidate workspace/p4/patches17/best.pt --study-offsets --workers 5
.venv/bin/python scripts/train_forms.py workspace/p2/form_data workspace/p4/patchflow17 --fine workspace/p2/fields64 --subset clean --codec workspace/p4/patches17/best.pt --batch 16 --epochs 320
p=workspace/p4/patch17
.venv/bin/python scripts/pack_forms.py "$p/production.pt" --production workspace/production-wtjButX4/train/production.pt --codec workspace/p4/patches17/best.pt --flow workspace/p4/patchflow17/best.pt --cell workspace/p2/study/wide17/best.pt --feedback workspace/p2/study/feedback17/best.pt
.venv/bin/python scripts/export_native.py --production "$p/production.pt" --out "$p/deploy"
.venv/bin/python scripts/verify_patch_flow.py "$p/production.pt" "$p/deploy"
.venv/bin/python scripts/trial_forms.py "$p/deploy" workspace/p4/dev_slope --suite dev --mode coarse --guidance 1.5 --slope-offset
.venv/bin/python scripts/score_forms.py workspace/p4/dev_slope
```

本機 bash scripts/build_runtime.sh 成功，bash scripts/test_cuda.sh 通過 134 項，1 項 Starlette 棄用警告。新流模型曾於第 5 輪暫停再以 --resume 恢復。兩例 C++ 對 PyTorch 最大場差 1.38e−7，內外號差異 0。部署包沿用材質及時間軸專家，未證實聯合學習收益。

## G2 第五輪審查與取捨

本輪程式 [b6f3b0b](https://github.com/Yojui-Zhang/GENESIS/commit/b6f3b0b)。維持 MAB-1.1，優先 G2。以下決策只適用目前的 64³ 家用品實驗。

| 提案 | 處理方式與可推翻條件 |
|---|---|
| 重疊融合與全域注意力 | [LoG3D](https://arxiv.org/abs/2511.10040) 的分區重組可借鑑。現有 PatchCodec 使用共享卷積、8³ 空間碼及 4³ 子塊重排，區塊間已有資訊交換。先測跨界誤差與真值斜率監督。獨立分塊解碼才比較重疊融合，禁止跨衣層或鎖區平均。另測 4³ 上的四頭全連接注意力，未測高解析稀疏注意力。 |
| 部件語法、物理樹與 Δ | 採用部件計畫作下一個受控實驗。先給人工正確計畫測生成上限，再換離線教師輸出測規劃誤差。驗證單位、局部框、父節點、軸向、限位、接觸對與可換件 ID。父子關係需無環，接觸與閉鏈可有環。保留整體輪廓與共享座標。Qwen 蒸餾尚無部件規劃驗收。現用詞及三字元雜湊，CLIP 僅作評估。兩個向量各減同一背景均值不改變兩者的差，餘弦可能改變。先測挖空／填平、加／拆配件的成對操作、非目標漂移與鎖區，再決定是否學習 Δ。 |
| 有向邊 | [AnySurf FDG-D](https://arxiv.org/abs/2605.26149) 與 [TRELLIS.2 O-Voxel](https://microsoft.github.io/TRELLIS.2/) 分開評估。先做無學習往返，固定記憶體比較開口衣片、雙層、孔及小件的方向、漏面、錯接與厚度。保留實體距離場供查詢。不採信固定減錯 80% 或 UDF 必然損失一半解析度。 |
| 統一主幹與多種子 | 先共用資料座標與評測。不同來源按資產家族隔離，Tripo 僅作比較，測試用鉸鏈不得混訓。單域與混訓等資源逐域對照後決定共享程度，Adapter 比例待測。閉合物件量水密、自交與非流形，開放衣片量合法邊界。每個部件按預期連通數檢查。跨層需有配對幾何與尺度才計侵入深度。 |
| 生成中防穿模 | 採用晚期候選投影的實驗方向。早期流狀態是雜訊，接觸樹提供查詢，尚無可直接套用的潛空間梯度。先在固定拓撲與可信層別下比較末端修正、最後數步投影、逐步投影，鎖點不動，逐候選重驗精確交面、最小間隙、姿態掃掠與變形代價，不合格回退。無法由離散檢查保證全時段無穿模。 |
| 接觸 JEPA | 延後至可重播的持久部件與接觸事件穩定，先驗證跨幀身分及動作反事實。不得由結構草圖自動放行 dynamic，亦未驗證原創性、毫秒成本或自主能力。 |
| 資源 | GTX 1080 Ti 實跑 FP32。未強開 BF16。此批訓練可駐留，擴量前量測磁碟串流與重算對 RAM、吞吐及重啟一致性的代價。 |

### 注意力生成對照

241 件訓練、36 件驗證，固定編碼器，訓練種子 17。流模型從 1,126,492 增至 1,143,260 參數。320 輪末驗證損失 0.45219 → 0.45126，兩者訓練峰值均為 845,566,976 bytes。兩例原生推理對 PyTorch 最大場差 1.35e−7 以內，內外號差異 0。

[配對記錄](results_layers/p5.json) 中每對數字依序為原版與注意力版。相同 C++ 執行檔、16 步、引導 1.5、無精修、固定離線評分器。240 例是已用過的回歸集，20 類各四種中英文措辭，生成種子 42、43、44。拒絕照算失敗。區間按類別重抽 10,000 次，無法反映不同訓練種子的變異。成本只統計有紀錄者，並行負載不同，不能推論加速。

| 配對 | 有效且水密、無檢出非流形頂點與自交 | 單連通體 | CLIP 第一名 | CLIP 前三名 |
|---|---|---|---|---|
| 開發集原始場 | 36 → 36 | 16 → 11 | 12 → 13 | 21 → 20 |
| 開發集斜率修正 | 36 → 36 | 25 → 22 | 13 → 12 | 26 → 22 |
| 回歸集斜率修正 | 239 → 238 | 100 → 100 | 57 → 57 | 94 → 89 |

單連通體各有 22 例得失，未見兩類 24 例第一名均只有 2 例。中文改寫 60 例第一名 3 → 4。單連通無法證實配件完整，類別命中無法證實編輯正確。獨立網格缺乏層間真值，穿透深度留空。保留注意力開關供消融，不升級部署。

### 重現方式

依前段環境與權重準備，改用空白輸出目錄避免覆寫。原模型的開發集分數見上一輪。

```bash
p=workspace/p5/attention17
.venv/bin/python scripts/train_forms.py workspace/p2/form_data "$p" --fine workspace/p2/fields64 --subset clean --codec workspace/p4/patches17/best.pt --batch 16 --epochs 320 --region-attention --seed 17
.venv/bin/python scripts/pack_forms.py "$p/production.pt" --production workspace/production-wtjButX4/train/production.pt --codec workspace/p4/patches17/best.pt --flow "$p/best.pt" --cell workspace/p2/study/wide17/best.pt --feedback workspace/p2/study/feedback17/best.pt
.venv/bin/python scripts/export_native.py --production "$p/production.pt" --out "$p/deploy"
.venv/bin/python scripts/verify_patch_flow.py "$p/production.pt" "$p/deploy"
trial=(.venv/bin/python scripts/trial_forms.py)
opts=(--mode coarse --guidance 1.5 --workers 4)
"${trial[@]}" "$p/deploy" workspace/p5/dev_raw --suite dev "${opts[@]}"
"${trial[@]}" "$p/deploy" workspace/p5/dev_slope --suite dev "${opts[@]}" --slope-offset
"${trial[@]}" workspace/p4/patch17/deploy workspace/p5/test_control --suite test "${opts[@]}" --slope-offset --compact
"${trial[@]}" "$p/deploy" workspace/p5/test --suite test "${opts[@]}" --slope-offset --compact
.venv/bin/python scripts/score_forms.py workspace/p5/{dev_raw,dev_slope,test_control,test}
.venv/bin/python scripts/compare_forms.py workspace/p5/test_control workspace/p5/test
.venv/bin/python scripts/train_forms.py workspace/p2/form_data workspace/p5/seam17 --fine workspace/p2/fields64 --subset clean --epochs 280 --batch 16 --seed 17 --patches --seam-loss
.venv/bin/python scripts/probe_codec.py workspace/p5/val --base workspace/p4/patches17/best.pt --candidate workspace/p5/seam17/best.pt --workers 5
.venv/bin/python scripts/probe_seams.py workspace/p5/val base17 candidate17
```

### 接縫對照

先在上一輪的 36 件驗證樣本上取距真值表面一格以內的位置。沿各軸比較預測減真值的二階差分絕對值，以格距正規化，每件各自平均後等權彙總。索引除以 8 餘 7 或 0 為跨界兩側，另報 4 格子區。原版有 31 件在 8 格邊界的誤差較高。這是離散場的診斷指標，沒有量測肉眼接縫。

`--seam-loss` 只在訓練將跨 8 格邊界的一階差分誤差權重提高至三倍，驗證和選權重沿用相同原始損失。相同 657,995 參數、資料、訓練種子與 280 輪預算。重建時給定完整輸入，無法推論自由生成收益。此資料亦用於提出假設及選擇權重，保留獨立測試集。

| 36 件平均或件數 | 原版 | 跨界加權 |
|---|---:|---:|
| 8 格邊界誤差 | 0.16450 | 0.16015 |
| 8 格內部誤差 | 0.14008 | 0.14185 |
| F-score @ 最長邊 0.5% | 0.70048 | 0.69155 |
| 法線誤差（度） | 25.27 | 25.45 |
| 輪廓 IoU | 0.8063 | 0.7983 |
| 有效且連通數、Euler 特徵均吻合 | 8 | 7 |

F-score 有 23 件下降、13 件上升，按物件重抽的平均差 95% 區間為 [−0.0182, −0.0010]。邊界指標改善伴隨整體退步，不啟用。直接抽取 64³ 取樣真值也只有 13/36 件符合上述拓撲條件，下一個表示實驗先量化離散化損失，固定抽取條件比對有向多交點與現有符號場。文字方向則優先測人工部件條件與成對編輯。長訓、多域合併及 JEPA 暫緩。

本輪 GTX 1080 Ti、PyTorch 2.7.1+cu126 執行 `bash scripts/test_cuda.sh`，137 項通過，Starlette 棄用警告 1 項。未做 Tripo 同條件比較、跨層動態穿透驗收或多訓練種子確認。

## P6 有向稀疏交點

P0 先讓原始三維資產往返，分離表示損失與模型損失。[本機評測摘要](results_layers/p6.json) 僅使用已開發過的驗證集。尚無文字或影像預測交點的模型，原部署與 SDF 碰撞路徑不變。

### 格式與邊界

- [C++ GXD1](../native/runtime/directed_rays.hpp) 沿用三軸取樣與微小格點平移。輸入為正規化到 (−1,1) 的逐三角形小端 float32 xyz。小端平台檔頭為 GXD1、uint32 邊長 n、uint32 事件數。每交點 12 bytes，依格邊和位置嚴格遞增。uint32 邊號為 ((axis×n+i)×n+j)×n+t，i、j 為軸後兩維循環座標，t 是軸向整數起點。uint16 位置以 (bin+0.5)/65536 解碼。法線為三個 int16 除以 32767，軸向正負表示穿越方向。座標轉回世界採 (格座標+shift)×2/(n−1)−1，shift 見 crossing_rays.hpp。原尺度和置中需另外保存。
- 同格邊最多 96 個交點。量化碰撞允許在本邊內調整一個 bin，報告 shifted_bins。原始近重合、超限及方向不一致的實體拒絕。網格抽取另有避免退化三角形的 adjusted_events，與量化位移分開計。檔案只存活躍交點，C++ 工作區仍有 3n² 個射線容器。路徑與內容雜湊由資料清單維護。
- [Python CSR 讀取器](../genesis_lite/gre/layers/directed.py) 保存變長交點序列。241 件 clean 訓練資料共 2,306,206 個交點，129,222 條邊有多交點。原先 njc-household-04057 的兩點量化衝突，修正後只移動一點一個 bin。241 件均可讀取，未逐件認證重建或碰撞。
- GXR1 預設與實體規則保留。GXD1 實體沿用封閉迴圈重建，法線不依奇偶重寫。實驗性 [sheet](../native/runtime/directed_sheet.hpp) 允許開放鏈，在格面上用不交叉配對，反向近平行片不在同邊自動封口。邊界驗證只檢查三角面及共享邊，缺少面積資訊的孤立交點計入 unused_hits。sheet_candidate_only 輸出需另驗頂點流形、自交、缺件和穿模，禁止當成已通過動態驗收的資產。

### 封閉家用品 36 件

同來源、64 格、完整真值，不用教師。SDF 以原有距離場及抽取器為對照。方向格式使用不同抽取器與更多三角面，無法將差異單獨歸因於方向。GXR1 與 GXD1 使用相同抽取演算法。

| 每件平均或件數 | SDF | GXR1 | GXD1 |
|---|---:|---:|---:|
| F-score @ 最長邊 0.5% | .87217 | .97844 | .97844 |
| 法線誤差（度） | 15.74 | 7.32 | 7.32 |
| 輪廓 IoU | .89691 | .97106 | .97106 |
| 有效且連通數、Euler 特徵吻合 | 13 | 17 | 17 |
| 極薄實體命中率 | .0681 | .5807 | .5807 |
| 極窄空隙命中率 | .0232 | .1775 | .1775 |
| 表示檔 bytes | 1,048,576 | 227,723 | 107,147 |
| 三角面 | 16,141 | 34,133 | 34,133 |
| 行程峰值 KiB | 15,420 | 13,868 | 13,846 |

另用 139 格重掃，極薄和極窄各有 20 件具合格射線，寬度小於 2/138，沿射線區間 IoU 至少 0.5 才命中，先在每件內平均。三組各 36 件均有效，無檢出自交。GXD1 相對 SDF 的 F-score 每件提升，平均差的物件重抽 95% 區間 [0.0686, 0.1540]。拓撲有 7 得 3 失，區間含零。檔案大小不含來源網格與預覽。SDF 程式會繪製預覽，多交點程式關閉預覽，峰值僅供診斷。

### 開放服裝 20 件

GarmentCodeData 驗證集每類依原順序取前四件。每件按最長軸縮放至 1.8，還原公尺後雙向各取 8192 點，拒絕計零。7 件來源本身有自交，全部保留。通過欄只要求連通件數與來源一致、未檢出自交和非流形頂點。

| 版本 | 5 mm F-score | 拒絕 | 通過 |
|---|---:|---:|---:|
| 初始對偶四邊形 sheets | 0 | 20 | 0 |
| 開放鏈 chains | .9336 | 1 | 3 |
| 折返代價加 2 turn | .8860 | 2 | 6 |
| 僅擁擠格面加 .8 complex | .9355 | 1 | 6 |
| 現行開放鏈 cloth64 | .9853 | 0 | 4 |
| 現行開放鏈 cloth96 | .9470 | 1 | 5 |

早期試作只保留結果摘要。選用 64 格開放鏈作研究對照，仍有 15 件多出連通件、7 件有非流形頂點，兩者可重疊。未檢出自交不代表衣物與身體間無穿透。下一輪優先從來源網格提取實際開口、折返和跨面連接標籤，與僅憑法線配對比較。保留小件，不以只取最大連通體提高分數。先固定連接真值驗證解碼上限，再學習活躍邊、交點重數、方向與位置，最後測無真值條件生成。

### 重現

使用新輸出目錄。需先備妥 P5 的資料與 P3 服裝來源。執行 bash scripts/build_runtime.sh 後再啟動評測，以免重建期間雜湊改變。完整 bash scripts/test_cuda.sh 通過 142 項，另有 Starlette 棄用警告一項。

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
.venv/bin/python scripts/prepare_directed.py workspace/p6/train64
.venv/bin/python scripts/probe_directed.py workspace/p6/solid64 --workers 5
.venv/bin/python scripts/probe_sheets.py workspace/p6/cloth64
.venv/bin/python scripts/probe_sheets.py workspace/p6/cloth96 --side 96
build/runtime/bin/genesis-crossings decode workspace/p6/train64/njc-household-04057.gxd workspace/p6/replay --directed --no-preview
```

開放衣片的 encode 和 decode 都需加 --directed --sheet。掃描、重建與品質檢查是獨立步驟。上例為量化衝突案例，能否封閉重建以原生檢查為準。

本輪有向稀疏格面驗證見 [G2 連接審計](G2_LINK_AUDIT.md)。GLE1 未達 WP-C，保留啟發式預設。
