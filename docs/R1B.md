# G2 R1b · 來源封存與短跑預登記

沿用 [R1a](REUSE.md) 的 G2 / R02、R09、R12–15。依 AL-1.3 §5.4–5.5，既有 Household Objects: Verified 3D by notjustchairs.ai，CC BY 4.0，來源與轉換見 [歷史協議](P0_LAYERS_PROTOCOL.md)。僅本機既有教師輸出，外部預訓練污染未知。重現用 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 .venv/bin/python -E -m scripts.r1b.data NEW/split.json。清單 [固定輸入](../configs/r1b.json)，輸出 SHA-256 404dca5f527bb47a977fb903bc51ad91b8386c15294987126c7d8ccbf9266db1。

434 件，305 訓練取 241 clean、36 驗證，64³ 僅含前兩組。既有 codec 第 278 輪，原注意力第 320 輪。原 P5 的 240 題兩版已開封，只供回歸。54 test、39 unseen 依來源、種子、摘要、正規化圖說、八種訓練姿態下 32³ 軟佔據 Dice ≥.96 做傳遞合併，147 近似對、375 群。一群跨舊 train/val，驗證只作開發。93 中隔離 9 件與開發重合、16 件同群，另封存 12 件。保留同分布 31、類別與已知形狀詞新組合 6、留出標籤 19。僅未見資產，舊測試曾見兩個類名，不能當終局獨立整族盲測。分群無法排除其他近似或共用生成器偏差。

短跑只用開發集。原注意力、DINOv2 SwiGLU、等線性乘加數普通 SiLU 前饋、TRELLIS.2 調制區塊適配，皆寬 32、同 codec、clean、batch 16、320 輪排程取前 5 輪，固定 17/29/43。以每臂第 5 輪 EMA 同噪聲驗證損失作可行性篩選，三種子全部優於注意力且均值改善 ≥1%，SwiGLU 另須勝等量對照，才考慮長訓。保留所有失敗。種子 17 的 SwiGLU 另做 2+3 還原與不中斷逐張量比較。原生整包對照沿用 verify_patch_flow.py，原場最大誤差 ≤1e-5、符號變化 0，拒絕衝突偏移。CPU FP32 4 執行緒、每臂 300 秒、RSS 6 GiB、總輸出 2 GiB，各自新目錄。短跑不足以驗收品質，未進長訓即保留留出集。正式比較尚須另登記形狀、薄片、接縫、拓撲、鎖區、接觸、域外、成本與獨立確認門檻。

## 拆解範圍與結果

[Microsoft TRELLIS.2 固定源碼](https://github.com/microsoft/TRELLIS.2/tree/75fbf0183001ed9876c8dbb35de6b68552ee08bd/trellis2) 與 [MIT 授權](../third_party/trellis2/LICENSE)。本機唯讀查核資料在 workspace/reuse/sources/trellis2-75fbf01.yfV6Zval。未安裝、執行上游程式或下載權重。TripoSG 本機 fc5c409 的 triposg_transformer.py 明示另含 HunyuanDiT 社群授權來源，排除。

| 固定檔案 | SHA-256 | 用途 |
|---|---|---|
| LICENSE | d9a1b1e30d633d5732ea18e3cba9538d293ebc53e1a9e4e96ab739e0c5c4f1cb | 保留全文 |
| trellis2/models/sparse_structure_flow.py | 52182c80687e6544d97fc0fcbede738503623376ba29349004d7cc796c6b8efa | 對照初始化與條件傳遞 |
| trellis2/modules/transformer/modulated.py | 11fc0179bb68eac6898b0d5c1e73fbdf9012e160c99e77d8ac6a9df6c2e25f83 | 移植 ModulatedTransformerBlock 的雙殘差及六組調制 |
| trellis2/modules/transformer/blocks.py | 2b313c1c5d523231f5dcdc00f86d530033087bb6539de378e75261b3ccb2dfbf | FeedForwardNet 的四倍寬 tanh 近似 GELU |
| trellis2/modules/attention/modules.py | c055ef95e997233dbec331a3d505a066c52817998726ed2a766d2936790eb65a | 核對投影，沿用 GENESIS 四頭運算 |

[適配層](../genesis_lite/gre/layers/region_modulation.py) 用同一次 FormFlow 文字與時間摘要，沿用區域與注意力投影介面，換成無仿射正規化與非零輸出投影，零閘啟動。--region-variant modulated 啟用，plain 為兩線性層 SiLU 對照。未移植交叉注意力、O-Voxel 或整個生成主幹。預設與原權重格式可回退。未測 G2/G3 參數共享，無跨請求快取。凍結 codec 的八姿態結果在單次訓練重用，不跨對照臂或權重步重用可訓練結果。

[三種子原始彙總](results_reuse/r1b.json)，每組 80 更新。E1 工程相容，品質停損。

| 版本 | 可訓參數 | 17 | 29 | 43 | 平均損失相對改善 |
|---|---:|---:|---:|---:|---:|
| 注意力 | 1143260 | 1.36642480 | 1.38199329 | 1.37793374 | 基準 |
| SwiGLU | 1177660 | 1.36642420 | 1.38199306 | 1.37793219 | 0.000058% |
| 普通前饋 | 1177572 | 1.36642241 | 1.38199365 | 1.37793303 | 0.000066% |
| 條件調制 | 1225756 | 1.36648750 | 1.38187695 | 1.37792969 | 0.001398% |

三者皆未達 1%。條件調制在 17 退步。SwiGLU 未勝等乘加對照均值。不可由五輪推論收斂後排序。所有臂末步 CPU 亂數一致，17 續訓的完整 last.pt 各欄與不中斷相同。12 次主訓練迴圈各 8.21–9.32 秒，最高 RSS 1412484 KiB，另做 2+3 續訓。試驗目錄約 531 MiB。四版訓練種子 17 經 pack_forms → export_native → genesis-run，16 步、引導 1.5、中英文各一題，8/8 原場最大絕對差 1.365e−7 以下，符號變化 0，衝突偏移皆拒絕。舊匯出器提示追蹤、GRU 批量與索引限制，僅驗 batch 1。無新權重進正式部署。停止本方向長訓，不開留出與保留集。形狀、薄層、接縫、拓撲、接觸、鎖區、拒絕與域外品質均未測。下一輪先查低幅度是否由早期閘值、條件注入或既有表示造成，另立完整主幹協議。

本機結果 workspace/reuse/r1b.TrL83RZK。從根目錄重現需原鎖定資料、專案權重與已建置 runtime。

```bash
d=$(mktemp -d workspace/reuse/r1b.XXXXXXXX)
bash scripts/r1b/short.sh "$d/pilot"
bash scripts/r1b/native.sh "$d/pilot" "$d/native"
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 .venv/bin/python -E -m scripts.r1b.report "$d"
```
