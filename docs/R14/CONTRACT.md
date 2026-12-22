# Q/L/N 交接契約 · r14.1

只研究明示條件下新建單個平行銷套筒。排除既有物件修改、動態、傾斜、照片、材料及世界提交；尤其不可把修復轉成新建。這是離線實驗傳輸格式，底層仍用原生 section-request-v1。

## UTF-8 JSONL

每行一筆，無重複鍵、無額外鍵、無非有限數，不得依檔名、順序、ID 推論。ID 為隨機不透明識別碼。公開練習範例如下。

```json
{"id":"c719f824","lang":"zh-Hant","text":"全部長度以格計。新建一個套筒，孔中心 X 為 0.7、Y 為 -0.15，X、Y 半軸各 2.75、1.2。銷半徑 0.81，徑向間隙 0.06，平行偏心上限 0.03，最低壁厚 0.75，要求半深 1。"}
```

L 輸出每個 ID 恰一行。Q 以獨立金標比對。距離以千分之一格整數傳輸，禁布林、浮點、缺省填值。center 和 axes 固定 XY 順序。所有長度均須明示或由題意精確換算。

```json
{"id":"c719f824","action":"create","plan":{"center":[700,-150],"axes":[2750,1200],"radius":810,"gap":60,"offset":30,"wall":750,"half_depth":1000}}
{"id":"4d2ab003","action":"clarify","plan":null}
{"id":"9ec10764","action":"unsupported","plan":null}
```

- 限定範圍 center 各 [−1000,1000]，axes 各 [1000,3000]，radius [100,3000]，gap、offset 非負且和 ≤500，wall [100,2000]，half_depth [125,1500]。不接受捨入近似。語言為 zh-Hant 或 en。Q 固定全部為格或 grid pitches，包含明示直徑與總深的換算，禁止暗設實體比例。
- 已明示超域、非支援操作、非格單位或無法精確表示為 unsupported；其餘缺項、歧義、矛盾為 clarify。完整合法條件即 create，即使實體最終不可行。錯碼、逾時、模型棄答與未執行由外層記錄，不計正確澄清。
- Q 擁有 id → pair、分組、金標、隨機種子及分母的私有映射。每個 create 同一計畫展開三個種子 17、29、43，由 N 接收獨立 seed 參數，L 不看 seed 或收據。每筆分臂保留原文輸出摘要、解析狀態、計畫、原生請求摘要及各 seed 結果。錯誤 create 僅在隔離環境評測，無世界寫入，對負例的 create 視為錯誤提案，不得視為正確拒絕。
- N 先驗範圍再除 1000。沿用 R12 C，scaled、flat、adaptive、original_first，pin.gap=(gap+offset)/1000，pin.growth=min(.35,max(0,(radius+gap+offset)/1000/cos(π/48)−min(axes)/1000))；兩 guide=true，wall.allowance=1，wall.minimum、wall.half_depth 取計畫，measure_first=true。名義間隙與偏心須分開保存。不得重加偏移、交換半軸、截斷數字或自行重試修提示。
- L 工具介面約定 `--input INPUT.jsonl --arm base|candidate --out NEW_DIR`，輸出 predictions.jsonl 與獨立執行日誌。N 工具介面約定 `--plans PLANS.jsonl --seed 17 --out NEW_DIR`，輸出 receipts.jsonl。實際命令前綴由各處在 D1 提供，未假定已存在。每張回執至少含 id、seed、status、reason、request_sha256、report_sha256、mesh_sha256，無產物為 null。status 限 PASS、FAIL、UNVERIFIED、NO_CALL。非 create 或解析失敗一律 NO_CALL，記原因。原生過程失敗禁止用舊物件填補。
