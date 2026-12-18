# G2 架構決策與實驗順序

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
