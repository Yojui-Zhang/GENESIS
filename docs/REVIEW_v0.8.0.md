# v0.8.0 獨立架構審查

依據：使用者提供 Gemini 評析、實際 v0.7.0 code、相關公開研究與本版程式測試。原先 34 項 v0.7 tests 已重新通過。本版重構後以新契約重寫驗收，不能把不同版本測試數量當成品質排名。

| 問題 | 判斷 | v0.8 實作 / 界線 |
|---|---|---|
| 同名 Genesis World | 名稱衝突有實際風險，但不必改品牌；未核實特定 Stars、發行日期 | Python package/CLI 改 `genesis_lite`/`genesis-lite`。Genesis World/Nyx/Quadrants 作技術參考，未直接整合。 |
| 打包≠統一 | 成立 | 明確神經符號系統。Native material+rank 共同編碼器有聯合梯度；LLM、emotion 獨立。未取得整體 3D/4D latent 聯訓證據，不放棄終局研究。 |
| 純文字 registry 缺空間接地 | 成立 | Planner 使用 AABB、重心、質量、自由度、支撐區域、現有物件；具型別 plan 和確定性 layout。支援受限空間關係，非通用 3D 規劃；座標編譯不是神經理解。 |
| 教師品質與 tiny-SD RGB | 成立 | 8B 教師/0.6B 預訓練學生 + validated SFT，真實八通道材質替代 RGB teacher。未驗證外部權重；不宣稱最新最高品質。 |
| 重造物理/渲染 | 成立，具體工程年數/倍數未證實 | MuJoCo/Mitsuba adapters，reference baseline。MJCF/OBJ/BSDF 轉換與 preview 測試通過；真正外部引擎 tests skipped。精確碰撞與人體需額外驗收。 |
| 過早相容 | 成立 | 舊版並行模型與 CLI 退役，不在主線保留舊權重。舊世界資料可先匯出純 snapshot。 |
| 同步逐層搬運 | 風險成立，70% 非本案實測 | 刪除自研 hooks。全量駐留/標準 Accelerate/NF4；訓練 LoRA、checkpointing、native microbatch；不冒充 training optimizer offload。 |
| 情緒/自主割裂 | 成立 | Emotion 更新內部狀態，fear/energy/鄰近影響 rule policy，產生行為/馬達目標；未訓練策略或長期語意記憶。 |
| 長世界全量快照 | 成立 | append-only delta events、keyframe、branch、region ID、SQLite atomic append；目前 journal 仍有記憶體成長，尚無完整延遲喚醒/多觀測者因果調度。 |

## 外部參考

- OpenAI, Scaling Laws for Neural Language Models, https://openai.com/index/scaling-laws-for-neural-language-models/ 。定義的是交叉熵經驗 scaling laws，非通用任務準確率極限。
- Qwen3 模型卡：https://huggingface.co/Qwen/Qwen3-0.6B 、https://huggingface.co/Qwen/Qwen3-8B 、https://huggingface.co/Qwen/Qwen3-1.7B 、https://huggingface.co/Qwen/Qwen3-4B 。採已知文字架構作可比基線，不追逐最新版本。依模型卡授權，實際下載自行鎖 revision。
- MatLat (CVPR 2026): https://matlat-proj.github.io/ 、https://arxiv.org/abs/2512.17302 。本案借鑑多通道世界空間 latent，未移植其預訓練 VAE、資料與完整多視角演算法。
- Genesis World: https://github.com/Genesis-Embodied-AI/genesis-world 、https://genesis-world.readthedocs.io/en/latest/ 。具多物理/渲染/跨平台編譯器；可作後續 adapter 候選，非本案已完成依賴。
- MuJoCo: https://mujoco.readthedocs.io/en/stable/python.html ；Mitsuba: https://mitsuba.readthedocs.io/en/stable/src/generated/plugins_integrators.html 、https://mitsuba.readthedocs.io/en/stable/src/generated/plugins_bsdfs.html 。
- ambientCG: https://ambientcg.com/ 、https://docs.ambientcg.com/license/ ；Accelerate Big Model Inference: https://huggingface.co/docs/accelerate/usage_guides/big_modeling ；LM Format Enforcer: https://github.com/noamgat/lm-format-enforcer 。

## 不能視為已達標

真實語意基準未執行。超擬真人體、相同世界下高品質多視角影片、生成材質的物理真值、GPU 效能、正式 MuJoCo/Mitsuba runtime 仍缺證據。原版約 644K 模型與新版 native 模組不能單純比參數：新版語意使用獨立預訓練 0.6B 級 backbone，統一總容量尚需載入實際權重計數。現有固定預算為可調執行限制，非固定物件槽。技術成熟度以證據為準。
