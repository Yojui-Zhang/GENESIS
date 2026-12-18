# GENESIS v0.9.0 — 品質雙軌與驗收

## 1. 版本判斷

原 v0.8.0（36 pass / 3 skip）缺少 shot-level 時間軸與 camera/physics 的獨立測量、Normal Map 未接入 reference shader、球體 UV 方向不對齊、材質品質評估偏重 reconstruction，語意評分可能把具有相同屬性的不同 anchor 混淆。v0.9.0 針對這些實際缺口迭代，保留原本 world contract、外部規則、物理／渲染 Adapter、獨立情緒及動態記憶體。

A: Prompt/Typed Plan -> world snapshot -> ShotIntent -> geometry camera compiler -> Storyboard + MotionTrack -> physics rollout -> hashed capture. B: immutable capture + PBR assets + optional separate light presets -> renderer adapter -> image + hash + diagnostics. 動作與攝影機不互相修改；B 不運行物理。兩者可用獨立工作流程 debug。

## 2. 實際測試結果（CPU）

| 測試 | 結果 | 解釋 |
|---|---:|---|
| v0.8 原測試 | 36 passed / 3 skipped | 重構前已重跑 |
| v0.9 全測試 | 51 passed / 3 skipped | 包含原 36 與新增 15 項；無失敗 |
| 4 s 場景 | 240 ticks / 24 frames / 3 shots | 6 fps 取樣，不等於實際渲染速度 |
| 4 s 關節 | 最大單 tick 0.042012 rad，0 超限 | 桌上單關節雕塑，不是人體 |
| 4 s 構圖 | 所有指定主體 AABB 角點可見比例最小 1.0 | 不含 occlusion，不是藝術品質 |
| 60 s 測試 | 3600 ticks / 60 samples / 2 shots | 單一 hinge 測試場景，13.218 s CPU；身份不變、0 超限、0 ground proxy penetration |
| 光源比較 | neutral / warm / cool 的 nonlight hash 相同，PNG hash 各異 | 三張 480×270 參考圖；沒有重建物件 |
| 渲染品質 | 480×270、3 張代表性分鏡與 3 張光影對照 | 實際輸出；非正式 path tracing |
| C++ | Release build 成功 | 修正 single-config 未最佳化與 mesh AABB broad-phase；未宣稱全系統加速倍率 |
| 語意 | 240 筆 v9 test 合成語意成功建立且 compiler 驗證 | 12 個 category；未取得真正神經模型 score |

初次高超取樣嘗試逾時，部分輸出未完成；檢查後修正 CMake Release 設定及包圍盒預篩，160×90 AA2 三張用 1.962 s 完成；480×270 AA1 三張分鏡 4.166 s、三張光影 4.136 s。不同解析度不可直接做效能倍數。這些數字受環境負載影響。

## 3. 同條件材質消融

32 組 32×32 程序化 PBR、25 train / 7 val，12 epochs、batch 4、width 32 / channels 16 / latent 4、同初始化 seed 42、三個取樣 seeds 42/43/44、12 Euler steps。兩種 objective 比較，另以同一 balanced checkpoint 比較 Heun。資料不是正式 test、不是 ambientCG。以下為 generated paired diagnostics；每列是與一個對應目標材質的差異，不能等同視覺擬真度。

| 指標（越低越好） | legacy Euler | balanced Euler | balanced Heun |
|---|---:|---:|---:|
| Albedo MAE | .15680 | .15812 | .15818 |
| Roughness MAE | .05990 | .06279 | .06300 |
| Metallic MAE | .04825 | .04435 | .04464 |
| Normal angle (deg) | 10.52084 | 10.77439 | 10.76966 |
| Albedo detail gradient MAE | .04481 | .03280 | .03288 |

Balanced Metallic 改善約 8.1%，細節梯度誤差改善約 26.8%，但其他指標小幅退步，不能說全面改善。Heun 沒有證明值得雙倍速度求解，故預設 Euler，保留可選 Heun。與 v0.8 報告的少資料、不同訓練輪數結果不直接比較。完整 reconstruction、生成、種子、各資產數據見 `results_v0.9/material_ablation.json`。

## 4. 雙軌正式驗收（尚待完成）

| 優先級 | A：語意／幾何／分鏡／動作 | 建議驗收 |
|---|---|---|
| P0 | 強師與學生同資料 Benchmark | ≥200 獨立、Overall ≥85%、同尺度及教師差距 ≤5pp；每類 ≥10、≥70%、參考與教師差距 ≤10pp；matched tokenizer NLL ≤110% 參考曲線。真實模型未測。 |
| P0 | 多鏡頭/不同 FPS/world snapshot | 同一物理 tick 的 state hash 不變；物件 ID 和 committed assets 不漂移。測試已通過。 |
| P0 | 物理與運動 | 物理接觸真值、足滑、步態、關節速度/加速度/jerk、穿模與 IK 殘差；reference 僅近似。正式 MuJoCo 待測。 |
| P1 | 模型細緻度 | UV 一致、輪廓/幾何多視角誤差、LBS、LOD；lathe/mesh 基礎已測，真人/任意 geometry generation 未完成。 |
| P1 | 時間跨度與劇情 | 60 秒、10 分鐘、分支回放、長期代理記憶；單 hinge 已通過 60 秒，不外推至複雜場景。 |
| P1 | 分鏡美學 | Shot intent 語意評分、主體遮擋率、cut continuity、攝影運動；目前 AABB 近似、結構正確，不等於攝影美學。 |

| 優先級 | B：材質／光影／渲染 | 建議驗收 |
|---|---|---|
| P0 | 真實 PBR 多通道資料 | held-out 真實資產重建 Albedo ≤.05、Roughness/Metallic ≤.08、Normal ≤10°；多種子條件生成再另測。 |
| P0 | 兩條後端同世界 | 相同 capture、asset hashes、鏡頭與光源；渲染變更不影響 world hash。以實際 Mitsuba 跑 scalar_rgb、CUDA variant，量測峰值記憶體與耗時。 |
| P0 | 重新打光 | 凍結材質與幾何，切換至少三光源；多視角、陰影/間接光、曝光一致性、材質無烘焙陰影。 |
| P1 | 真實人體、毛髮、SSS | 接入合法真實網格／骨架及皮膚資料；物理真值與視覺資產對齊，避免只增加 primitive。 |
| P1 | 高擬真盲測 | 與真實照片/影片或可信 path-traced baseline，在相同場景多視角，測 perceptual metrics、時間 flicker、人工盲測；不能只看 MAE。 |
| P1 | 神經外觀 | 研究世界空間 neural shader / MatLat 類先驗、跨專家 3D/4D latent；目前僅多通道小型 flow。 |

上述門檻為工程選定，未經大量資料校準；不能宣稱 OpenAI 官方參數-準確率曲線。對外報告需區分結構/規則、真實神經精準率、物理、渲染及美學。缺外部依賴不得改成成功。所有模型和正式資料自行下載；不新增硬體硬條件。後續可替換成熟引擎而不重訓世界語意；任何新增物種仍由外部 registry 定義。

## 5. Known limitations

- A 的動作為馬達目標＋近似物理，尚非完整角色步態、姿勢生成、IK contact planning 或長期自主 AI。Smoothstep 連續速度但不保證連續加速度，也不能解決接觸造成的速度突變。分鏡模型只是可用現有語言模型的 typed adapter，尚無專門蒸餾或實測。
- 視覺與碰撞 proxy 仍可能不匹配。lathe 是程序化建模、沒有從文字創造任意 mesh；需要真實幾何先驗。相機構圖以靜態 AABB/追蹤中心為準，不保證運動遮擋。
- Reference shader 不是 path tracing，Normal mapping 有退化 UV fallback，SDF 需明確 UV mesh 才能 normal map。Mitsuba 參考與正式 BRDF、光源及色彩管理仍需對照。Supersample 使用 display-space resize，非 HDR 域抗鋸齒，不能當物理正確 AA。
- Capture JSONL 保留完整快照以方便隔離／診斷；長世界後續應用 delta/asset manifest、分區和 keyframes 減少空間。並非無限世界。`plan-shots` 不自動產生全身動作資料。
- 目前語意/PBR/物理/渲染專家仍非完整端到端世界模型。沒有 CUDA 或外部模型權重，MuJoCo/Mitsuba/CUDA 的 optional tests 跳過。無真實 PBR、真人或超擬真影片 benchmark。最終品質不能先行認定。
