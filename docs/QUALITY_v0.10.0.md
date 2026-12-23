# v0.10.0 G2 品質驗證與未達標事項

最高規格 MAB-1.1 未更改；本次只改善 G2。M1、M2 與 G1–G5 都不能以本次單元測試通過代替終局驗收。

## 實驗條件與可重現性
- CPU PyTorch 2.10.0+cpu，2 threads；無 CUDA、MuJoCo、Mitsuba。100 組程序化 SDF，24³，5 類（ellipsoid、torus、vase、creature、double_lobe）。60 train/20 validation/20 test，幾何 SHA 不重複；同一形態家族均出現在訓練與測試，非未見類型、非外部真實資料。
- 生成基線 global：67,601 參數。空間錨點 spatial_anchor：112,593 參數。相同 16 channels、8 latent channels、seed 42、batch 8、lr .001、35 codec epochs、60 flow epochs；anchor 額外參數，故非嚴格等參數比較。訓練使用 validation loss 選擇各階段 checkpoint。Residual Expert 24,242 參數；合併幾何專家 anchor 共 136,835 參數，不含其他 G1/G3/G5 專家。訓練 240 pairs / validation 80 pairs，20 epochs，seed 90210。教師權重不包含，沒有實際教師蒸餾。
- 矩陣 10 個測試資產（依 manifest 前 10 個、每類 2 個）、2 seeds (42,43)、5 steps (4/8/16/32/64)、4 refine budgets (0/1/4/8)，每架構 400 結果。參考修正用 x/y 正反 4 個量化深度視角，z 正反 2 個視角保留評估。另純文字精修各 80 結果，不接收真值或深度；學習 critic 僅從訓練樣本取得 IoU 監督。所有測試目標是合成樣本。
- 3D surface F-score：以 2,048 個面積加權取樣點／mesh、正規化 [-1,1] 空間距離閾值 .10 計算；Chamfer L1 是雙向最近點距離均值；正常角度是最近取樣法線的角度均值。invalid mesh 於 valid-only 指標分開列出，全體 F-score 計 0。IoU 越高越好、距離越低越好。深度 metric 是量化 first-hit/輪廓誤差，非任意相機 RGB 真實照片。未量測完整 GPU peak memory、真實世界尺度、自交、部位拓撲完整性或人類盲測。

## 失敗與改善
1. 首次 codec 在體積不平衡下幾乎全空（`failed_codec_training.json`；驗證 loss plateau 0.19746）。修正為內外符號平衡 + near-surface 權重，latent bounded、decoder 移除飽和 tanh。最終 global codec 末輪 validation loss 0.04374。不同 loss 不可直接做品質改善百分比，重建能力另外以 oracle control 評估。
2. global 的同 seed 跨提示造型嚴重相似；新增 spatial_anchor（粗 4³ 空間 latent 錨點 + residual flow）。近類別判定 2/10 → 8/10，32-step mean IoU 0.2711 → 0.4657；F-score 0.4777 → 0.7076，Chamfer 0.1338 → 0.0854。這是同類型合成配對的最近家族判斷，不是 G1 語言準確率，更不是 OpenAI scaling law。anchor 多 44,992 參數，效果與額外容量皆可能貢獻；下一輪做等參數 ablation。
3. 第一版參考 refinement 出現一組非流形結果；將 mesh topology gate 放入每次接受前，重跑 800 條矩陣後均可通過已定義邊界/非流形/退化面檢查。此檢查不是完整自交、部位數或 topology genus 保證。
4. global 純文字精修 32 steps：IoU .2711→.4272（一輪）→.4529（四輪）；F-score .4777→.6006→.5853。critic 只學 IoU，不能代表完整造型品質。anchor 20/20 個 case 都拒絕所有候選，IoU 不變 .4657；不表示模型完美，表示 learned critic/proposal 無法在更強 prior 上識別或產生有效修正。預設不強制精修；需校準多目標 critic、分階段生成、局部 residual 及拓撲操作。
5. 不預設神經優於傳統：四視角直接 depth hull mean IoU .8812、ellipsoid + reference refinement .7752（10 assets）；anchor + 4 reference iterations at 32 steps .7712（20 asset-seed pairs）、heldout silhouette .9467；直接雕刻是合成資料上的強對照，不能用它代替純文字造物。Oracle codec 見完整真值 mean IoU .8125，只用於拆分瓶頸，不是生成能力。

## 技術選型、驗收與下一階段
- spatial_anchor 作為 CLI 訓練預設 METHOD，global 作 ablation；不同資料或模型規模需重新選型。生成 4 steps 在本次 anchor 平均 IoU .4691，比 32 steps .4657 略高；64 steps .4661，不存在強制「更多 step 更好」。不設定品質上限。流程支援 Euler/Heun，Heun 未完成大樣本對照。
- Reference refine 需提供觀測，先檢查矛盾與 lock，再提 bounded residual、驗證可見 loss 與 topology；未觀測 geometry 仍不確定。Text refine 依獨立 learned critic 接受候選，保留 exact lock、最佳候選及早停，但暫時不能保證神經品質改善。field 仍 dense SDF，曲面由 marching cubes，無 UV／rig／collision proxy／真實公尺尺度。
- export content-addressed kind、獨立輸出目錄及原子檔案寫入；可註冊到既有世界，靜態資產 CLI 已成功 instantiate → SQLite → reference PNG。沒有自動把未驗證動態碰撞、骨架加入世界。舊 G1–G5 功能仍可使用；新 G2 網路未與原本 Qwen、材質、情感端到端共享梯度，不是完整統一原生模型。
- 本次 69 pass / 3 skip，沒有新 GPU、正式光追或真實教師測試；影像為灰模參考預覽、無法與 Seedance/MiniMax H3 競爭。所有正式目標維持 MAB-1.1，不以「研究可發 paper」或小模型參數設上限。
- G2 下一個工作優先：合法真實 mesh/TRELLIS.2 輸出教師，拓撲獨立與跨類別切分，多尺度 sparse 3D 表示（解決 dense cubic 成本）、multi-view/mesh supervision、學習修正與多目標 critic ranking/校準，局部拓撲新增部位、rig/visual/physics 對齊與高頻幾何。以真實資產/教師、灰模盲測、未見形態與同參數/算力曲線比較。若既有技術卡住，按 R15 自研；保留直接 hull 或成熟 3D backend 作對照。

[已封存的原始數據](https://github.com/Yojui-Zhang/GENESIS/tree/01b9a78042f589e6f6c670e18693bbf95e049ae7/docs/results_v0.10)，含第一次失敗、改前改後、完整每個 case、未挑選的五類雙視角灰模。程式 `scripts/geometry_condition_benchmark.py` 及 `scripts/geometry_contact_sheet.py` 可重跑。參考圖各欄固定相同光與相機，均是 CPU 實際渲染，不是模型宣傳圖片。
