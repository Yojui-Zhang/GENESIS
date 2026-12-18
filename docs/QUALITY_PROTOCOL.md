# GENESIS v0.8.0 品質驗收規格

## 1. 語意品質與 scaling law

OpenAI 2020 研究的 empirical power law 為語言模型 cross-entropy loss 對參數 N、資料 D、訓練算力 C 的關係；不是每個參數量對應固定「理解正確率」，也不是任意小模型可以靠蒸餾必達的物理上限。因此用同任務實測比較，保留 OpenAI-style empirical loss fit 及任務 exact match 兩個獨立判準。此門檻是本案提出的工程規格，不是 OpenAI 官方標準或 Pareto 最優證明。

`make-benchmark` 240 個 case（14 curated、226 程序化 hold-out），涵蓋多種類、計數、顏色、位置、支撐、未見物種、現有物件 append。83 controlled、157 natural；英文合成分布不能外推中文或開放世界，後續需加入至少同規格的人工多語/長指令/未知 registry 測試。測試集固定 hash，訓練時不可看 expected。未執行/輸出失敗按 0 分，不准 parser 補答。`evaluate` 產生 valid、exact、counts、attributes、relations、object F1、分組表與 Wilson 95% CI。exact 要求同等種類、數量、顏色、材質、scale、dynamic、anchor/relation 與 replace/append 語意；不等於真正開放世界語意理解。

### 候選模型門檻

- 相同 benchmark hash、token/object/output budget，至少 200 cases。
- Exact match ≥85%，且距同參數區間 log(N) 插值 baseline 不超過 5 個百分點，距較強教師亦不超過 5 個百分點。
- 至少三個相異參數量、包住候選；NLL fit 需至少四個可比較基準，相同 tokenizer vocab hash、同 scoring token 數且所有題皆成功計算 NLL；fit `L(N)=E+A*N^(-alpha)`，alpha>0。候選 NLL ≤1.10×同尺度曲線。不可外推，不可把 parser 當參數模型。NLL 不可比較時報 `not_evaluated`，不是 pass。
- 上述 aggregate gate 為程式內驗收；正式產品另需自然語意分組、人工多語組、未見物種各自 ≥85%，並在更難獨立 holdout 複驗（此附加條件目前需人工核對報告，未自動 gate）。
- NLL curve 仍受資料與訓練算力差異影響，僅是同系列現有模型經驗參考，不是求得理論極限。記錄各模型 revisions、訓練量、dtype、實際參數、tokenizer、拒絕率、測試 SHA。不可直接比較不同 tokenizer 的 token NLL；必要時重新設計相容基準。

## 2. 材質品質

8-channel Albedo（線性 RGB）、Roughness、Metallic、Normal XYZ（OpenGL tangent-space），按資產 ID 分割。首先用 codec reconstruction 量測 MAE/normal angular error，再用生成流模型測同 prompt 的 material category、金屬/非金屬、表面紋理、多視角重打光；生成 range valid 只代表數值範圍正確。

提議後續實驗門檻（非目前已達標）：真實 held-out ≥100 種資產且金屬/非金屬均有足夠樣本；重建 linear albedo MAE ≤0.05、roughness MAE ≤0.08、metallic MAE ≤0.08、normal angular mean ≤10°；針對生成結果獨立評估材質類型、可平鋪性、結構與重新照明一致性。若無相應 ground truth，不得以重建 MAE 替代生成準確度。比較預訓練 MatLat 類方法、真實材質直用及生成材質，選品質/成本 Pareto frontier。當前 `eval-material` 已實作重建及 range 檢查；上述生成品質門檻需要額外實驗。

## 3. 超擬真與影片（待真實後端完成後）

同一世界狀態固定 camera intrinsics/extrinsics、光源、曝光、資產版本、解析度、spp，使用具合法授權的真人/產品/室內外場景，與成熟 path tracer、直接生成影片進行對照。至少測 30 場景 × 4 視角 × 3 光照與 10 段動態片；真正生成和外部資產重用分開計分。重打光前後不得修改材質 hash；回到原視角/光源時保持對應。量測同資產多視角 reprojection、depth/silhouette、時間閃爍/身份一致、接觸與穿模；PSNR/SSIM 只能對齊真值參考畫面時使用，不能當主觀寫實度指標。至少三位盲測評估者做隨機順序兩兩比較（擬真、解剖、光影、控制）。提議先達同場景成熟渲染 baseline 的 ≥90% 人工品質評分，再比較主流生成模型；不得以 primitive preview 或材質重建指標聲稱已超擬真。此段為實驗規格，目前未執行。

## 4. 系統品質與資源

記錄完整語意生成、world compile、材料、物理、渲染耗時；GPU peak allocated/reserved、RAM RSS、傳輸、模型實際參數與啟用容量。比較同畫質下首次建構、重渲染及 1/5/20 次修改成本。以 `pytest -q -rs` 報所有跳過，正式後端必須指定 MuJoCo/Mitsuba，禁止 fallback 冒充。事件記錄測分支回放、資產 hash、崩潰前後資料保護、region 遷移；SQLite 雜湊不是密碼學身份認證。長時間世界尚需完整因果喚醒/歷史壓縮測試。
