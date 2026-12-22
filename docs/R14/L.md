# L · 語意規劃候選

先讀[總表](README.md)、[交接契約](CONTRACT.md)、[G1a 結果](../G1A_RESULTS.md)及 [預測程式](../../scripts/predict_semantic_plans.py)。原 Qwen3-0.6B 確認全對 4/16、另 1 逾時，舊 LoRA 1/16。原 G1a 的 kind、relation 等欄位無法表達銷孔尺寸。舊題只回歸，舊分數不能當新對照。

- 假設為明示數值先綁定部位及單位，可改善完整計畫。base 用原底模配新契約直接解碼，candidate 用同一底模、同一輸出語法，外加確定性的帶來源數量綁定（詞段、單位、半徑或直徑角色與軸向）。只改這個因素。給兩臂相同公開定義與練習量；禁止逐題字典、ID 路由、自動補答案與依網格回饋重試。不重訓，不載舊 LoRA。對無效綁定的退路先寫入協議，另報候選前處理錯誤。
- 新建隔離 worker，不改舊摘要釘選檔。先驗底模、tokenizer、版本、輸出語法、無 gold 路徑與離線環境。工程回歸用 `bash scripts/test.sh tests/test_semantic_grounding.py tests/test_semantic_plan_prediction.py` 加新測試。不能把離線 Python 評測標成原生部署。
- D1 先報候選規約、雜湊、輸入截斷檢查及 8 題資源預估。D2 封兩臂後交 Q 調用，單臂 48 題各一次、greedy、同精度同設備，最多 2048 輸入、256 新 token，不截斷，超長列失敗。每臂最多 90 分鐘、12 GiB RAM、至多一張卡且兩臂串行；無卡可用 CPU，執行前固定。輸出、例外與逾時都要有列。
- 局部晉級須全欄含 action ≥36/48、每語 ≥16/24、配對全對 ≥16/24，較 base 淨增 ≥4 個全對配對，無任一語言退步，非建立題誤提 create 為零。另須過 N 端到端門。未過則回報錯誤分布、代價與反例，不增訓補救。
