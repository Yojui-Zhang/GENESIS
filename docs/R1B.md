# G2 R1b · 來源封存與短跑預登記

沿用 [R1a](REUSE.md) 的 G2 / R02、R09、R12–15。依 AL-1.3 §5.4–5.5，既有 Household Objects: Verified 3D by notjustchairs.ai，CC BY 4.0，來源與轉換見 [歷史協議](P0_LAYERS_PROTOCOL.md)。僅本機既有教師輸出，外部預訓練污染未知。重現用 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 .venv/bin/python -E -m scripts.r1b.data NEW/split.json。清單 [固定輸入](../configs/r1b.json)，輸出 SHA-256 404dca5f527bb47a977fb903bc51ad91b8386c15294987126c7d8ccbf9266db1。

434 件，305 訓練取 241 clean、36 驗證，64³ 僅含前兩組。既有 codec 第 278 輪，原注意力第 320 輪。原 P5 的 240 題兩版已開封，只供回歸。54 test、39 unseen 依來源、種子、摘要、正規化圖說、八種訓練姿態下 32³ 軟佔據 Dice ≥.96 做傳遞合併，147 近似對、375 群。一群跨舊 train/val，驗證只作開發。93 中隔離 9 件與開發重合、16 件同群，另封存 12 件。保留同分布 31、類別與已知形狀詞新組合 6、留出標籤 19。僅未見資產，舊測試曾見兩個類名，不能當終局獨立整族盲測。分群無法排除其他近似或共用生成器偏差。

短跑只用開發集。原注意力、DINOv2 SwiGLU、等線性乘加數普通 SiLU 前饋、TRELLIS.2 調制區塊適配，皆寬 32、同 codec、clean、batch 16、320 輪排程取前 5 輪，固定 17/29/43。以每臂第 5 輪 EMA 同噪聲驗證損失作可行性篩選，三種子全部優於注意力且均值改善 ≥1%，SwiGLU 另須勝等量對照，才考慮長訓。保留所有失敗。種子 17 的 SwiGLU 另做 2+3 還原與不中斷逐張量比較。原生整包對照沿用 verify_patch_flow.py，原場最大誤差 ≤1e-5、符號變化 0，拒絕衝突偏移。CPU FP32 4 執行緒、每臂 300 秒、RSS 6 GiB、總輸出 2 GiB，各自新目錄。短跑不足以驗收品質，未進長訓即保留留出集。正式比較尚須另登記形狀、薄片、接縫、拓撲、鎖區、接觸、域外、成本與獨立確認門檻。
