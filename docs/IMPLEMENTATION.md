# v0.8 實作說明

## 資料流

```
Offline: Qwen teacher → validated plans/events → SFT/Emotion training
         ambientCG aligned maps + registry descriptors → codec/flow/ranking training
Runtime: Prompt + registry summaries + existing scene
    → pretrained student / constrained schema → typed Plan → spatial compiler
    → atomic persistent World → event DAG / keyframes / region index / SQLite
    → emotion state + policy intent → PhysicsBackend → updated World
    → shared native appearance encoder → material latent flow → PBR maps / commit
    → RendererBackend + camera/light/environment → image / frame sequence
```

Qwen 與 emotion 是分開訓練的學生專家，不是共享梯度的全模型；`NativeModel` 的 registry rank、codec/flow 共享一部分 world conditioner（實際共享梯度由單測確認）。未用大型教師 logits、隱層特徵或 MatLat 預訓練權重。高品質教師可超過預設學生 1B 預算；每個已載入學生合計由 runtime 檢查。

## 關鍵契約與保護

- Plan 可變長 group，數量不固定 slots。支援 independent/left/right/front/behind/on/above 與 existing anchor；layout 由實際 AABB 尺寸放置，驗證重疊、支撐；不支援的支撐幾何拒絕。自然語言能力與幾何 compiler 分開測。預算耗盡時拒絕，不默默截斷。
- Registry 包含靜態/樹狀骨架/mesh/SDF/skin/morph；外部規則載入不改模型輸出維度。空間摘要使用 rest pose、collision parts 質量近似與支撐 AABB，非任意可變形真實幾何的接觸證明。
- Material maps 按資產對齊；Albedo 轉線性、Normal DX→GL、法線半球歸一、通道平衡 loss。採 rectified flow 在八通道 latent 上取樣，無烘焙光影 RGB teacher。跨視角重用相同資產。顏色鎖是可選的線性 albedo 均值約束，非像素顏色保證。
- MuJoCo adapter 建 MJCF、free-root quaternion、hinge/limit/friction/contact；collision 使用 authored box/ellipsoid proxy，複雜 mesh 僅為外觀。未驗證 MuJoCo 實際 step、完整自碰撞/CCD/平衡控制。Reference physics 為近似。
- Mitsuba adapter 從 world snapshot 產生 mesh/UV/BSDF/環境與光源，使用 path integrator；不支援完整 SSS/毛髮/布料及無 UV 的貼圖 CSG，霧氣明確拒絕；reference 預覽不實現所有 normal map/光追物理效果。未實測真正 Mitsuba 輸出。
- SQLite journal 保存 delta revision 及 keyframe，branch head 維持歷史；region ID 以物件中心分區，非保守 broad-phase 或完整因果依賴圖。記憶體 journal 尚需分段載入及壓縮；無限世界不可宣稱。外部物理求解器版本不在同一歷史中任意切換。
- Emotion event 更新七維虛構角色情緒，rule policy 讀取情緒/能量/鄰近觀測再產生意圖/馬達、morph 表現；尚未學習自主策略、長期語意記憶與社會互動。
- 記憶體依裝置與可用資源軟預算；native microbatch/AMP，language LoRA/gradient checkpoint/選配 NF4 或 Accelerate inference sharding。無自研同步 leaf hooks，沒有 FSDP/ZeRO training integration/optimizer state offload，非完整 Tela。

## 本次實測

見 TEST_RESULTS.txt。CPU preview、SQLite、材質輸出、scene export 皆跑通；外部模型權重、真實 PBR 資料、Mitsuba/MuJoCo/CUDA 未下載或未執行，真實品質尚不可判定。保留原先 v0.7 ZIP 不覆寫。未製作正式真人級樣片，避免以示意圖冒充產出。
