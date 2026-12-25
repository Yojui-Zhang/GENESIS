# VRD01-ACTOR-WIRE-1 · 虛擬世界實付行動／實得經驗資料視圖

`actor_packets.bin` 是唯一實驗原 trace 的**重新投影**，不是第二次實驗、資料外部取得、人類心理資料或模型訓練。機械派生共 7,696 筆 × 10B = 76,960B，SHA256 `1905833b61532c40ad1ad852ff347cc16cd86ffdf6a88b4fa82695111f2ecfd7`。來源 `receipts/trace.jsonl` 868,756B，SHA256 `ceebd25362d21b8c09149b415d9a453b5be8d5f7b81f98ad3603ac033f4a69b2`，原件 Git 4ac81318e390c99ca130ae76fbb5570674d629ca；凍結程式 ad3f3bb7538bca8740a325f76f3e99606c494c70。原件、評估者及資源紀錄保留，不用衍生資料取代證據。

## 確切衍生規則（沒有模型或新世界呼叫）

按原 JSONL 順序逐行，`b`（assessor-only）跳過；`c`/`r`/`e` 僅擷取 JSON 陣列第4元素（zero-based index 3）原封不動 hex decode 10 bytes；`r` 必須原 ok=1（已通過全部獨立收件）。串接 byte 原件，不重編、不反推未觀察的 receipt。所有 32 sessions 均有初始 RESET(tick=0) 和 public TERMINAL，另外4個內部 RESET(tick20/40/60/80)，包含明示教學重啟及實際付費路徑。TERMINAL value=1 是此次實際到達後交付 個體 的 public 行為結果，不是隱藏 fixture 真值、未選路線結果或反事實分數。

|Packet Type|Value|實際筆數|解讀|
|---|---:|---:|---|
|RESET|1|160|明示重開該 episode；保留合法前史，tick不重計|
|PRE|2|32|回程新證據前預測 (UNKNOWN=0 / OPEN=1 / BLOCKED=2)|
|PROBE|3|32|個體已選的動作方向 (0=直接繞行,1=左,2=右)|
|COMMAND|4|3704|開始支付一次步階的 cardinal action|
|RECEIPT|5|3704|實際 solver 執行後個體收到的 pose，value回應自身 action|
|POST|6|32|實付 probe/fixed macro 後預測；D直接繞行沒有 probe，post仍 UNKNOWN|
|TERMINAL|7|32|本次合法流程的實際終點回饋|

每筆 big endian `>BHHBbbbB`：type:u8, virtual tick:u16, paid cost:u16, cue:u8 (A=1,B=2), x/y/z:i8, value:u8。COMMAND/RECEIPT 中 value=1左、2右、3上、4下；每 tick=1/32s、1格=1/32m；命令碰阻時仍付 tick，不代表有位移。位元姿態/牆/fixture/裁判分數與原 source provenance 屬 evaluator raw 另存，不在投影。

## 消費者邊界（必守）

32 sequences 是 8 configurations、4 matched truth pairs、每配置4臂的設計性資料，教學和同史 pair 重複；**不能**當作 32獨立真實來源、32獨立訓練／heldout roots、外部校準或一般化證據。磁碟順序乃原實驗順序，若知道黑盒外的配置順序可反推 metadata，故不能將 whole stream、序號、物理 offset、配對表、fixture/arm/case/root ID 或 future packets 提供 policy。看不到 evaluator 原件亦非惡意存取安全保證；這是 cooperative consumer 契約，非 adversarial sandbox。每次只把一個合法 session 從 RESET 逐 packet 交給個體，在決策切點只交該時已可見 prefix；預測前不得供應其後的 actual decision/outcome；下一 packet 只能依原 logged action 後的到達時序提供。不得將 log replay 當作未選 action 可安全介入的 simulator。完成目前資料視圖不表示新的泛化研究通過，也不授權學習、實庫或 J2。

`PROJECTION_MANIFEST.json` 鎖版本、原/衍生 byte SHA、格式、總數及限制。原 evaluator receipt 與 actor-only view 必須保持分離；此衍生結果只是後續具身資料 ingestion 候選，不是任何正式架構/分數擴張。
