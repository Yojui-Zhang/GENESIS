# GENESIS — Agent 工程交接規範 v0.9.0

## v0.9.0 優先決策（覆蓋舊版執行順序，不改原始願景）

- Track A 與 Track B 必須獨立驗收。`cinema.py` 管理分鏡、固定 tick、motion contracts 與 frozen capture；`shot_planning.py` 管幾何接地構圖；`detail.py` 管可替換程序化建模；`cinema_render.py` 管不可變 capture 的影像輸出與光影測試。Renderer 不得重算世界物理或改寫材質。
- `world/motion.py` 提供 linear/smooth 共同目標曲線，後端選項記錄於歷史；不可把 keyframe target 當成動力學真值。`world/shading.py` 管切線空間 Normal 與包圍盒預篩；原生求交採 Release 並 profiling。
- `semantic_v9.py` 是中英及組合關係的合成資料工廠；真實語意與分鏡精準率未測，不得用規則代答。以同測試集、同參數尺度和 NLL protocol、每類閘門評估。
- 材質 balanced objective 是候選非全面勝出；保留 legacy 與 Euler/Heun 做消融。預設 Euler。區分 codec 與 conditional generation，真實 PBR 驗收待測。
- 本次 CPU 51 pass / 3 skip，4 秒三鏡頭、60 秒單 hinge、兩組光影測試已跑。下一優先是真實 MuJoCo/Mitsuba/CUDA 驗收、真實語意及 PBR 資料、動作/遮擋/人類資產；詳見 `docs/QUALITY_v0.9.0.md` 和 `docs/TEST_RESULTS_v0.9.0.txt`。歷史 v0.8 文件僅為基線。
- 不增加固定 GPU/VRAM 或物件數欄位。後續依 profiler 與品質門檻擴展；每次單一模組、契約、回歸測試。保留外部生物規則、獨立情緒、環境／光源、GSC 與原生統一模型遠期目標。

## 0. 不可遺失的終局願景

創建世界本身，再透過觀測得到影像/影片，而非逐幀抽卡。世界需具備持久物件身分、精準可編輯幾何、材質/光源/環境分離、物理一致性、自主角色與因果歷史。最終追求超擬真與高效能、可訓練的原生專家世界模型。`docs/Architecture_v0.4.0.md` 是歷史研究綱領；本檔及新版 REVIEW、QUALITY_PROTOCOL 是當前可執行約束。不能將歷史假設當成實測。

## 1. 當前狀態與架構決策

- [DECISION] v0.8 實際定位為 Neuro-Symbolic World Runtime + 學生模型專家。預訓練語言學生、獨立情緒模型、World Encoder/材質流/registry rank 與數值後端同一執行系統，不宣稱已成端到端 3D/4D 生成模型。長期原生統一表徵仍是研究目標。
- [DECISION] 訓練後可註冊生物規則、任意樹狀關節、幾何資產及環境光源；訓練使用無固定拓撲的幾何摘要，並非要求把骨架拓撲寫入權重。新物種正常運行仍依規則與後端可解能力。
- [DECISION] 強教師離線、0.6B 級預訓練學生；教師可超學生預算。維持預設學生合計 1B 參數預算且可配置；不硬編碼 3060/12GB。權重、資料集由使用者自行下載，不打包。
- [DECISION] 以成熟後端 MuJoCo/Mitsuba 為生產候選；自研物理和光線求交僅作參考、單測。可研究 Genesis World、Nyx、Quadrants、MatLat，但需先測 backend contracts；本版沒有導入該等專案程式或權重。
- [DECISION] 移除 legacy byte decoder、同步逐層 hooks 與舊版並行 CLI；歷史版本由先前 ZIP/Git tag 留存。以 `genesis_lite` 命名避免套件衝突，不要求修改研究品牌。
- [HYPOTHESIS] 世界空間材質、幾何一致性和狀態重用可改善影片控制與成本，必須在同品質基準下驗證。

## 2. 模組邊界

`planning.py` 語意計畫與空間編譯；`language.py` local teacher/student/LoRA；`materials.py` 通道契約、World Encoder、latent codec/flow；`training.py` 訓練及 checkpoint；`emotion.py` 情緒專家；`runtime.py` 權威世界提交；`world/` 規則、幾何、物理、渲染、事件 DAG/SQLite；`memory.py` 裝置及資源；`benchmark.py` 語意與 scaling gate；`quality.py` 材質量測；`api.py` 本機 API。上層依 Protocol；底層不得依 CLI/UI，不在 forward hooks 內搬運所有模型參數。共享契約必須有型別、輸入驗證、guard clauses、SRP、DRY、SOLID；Python 3.10+、原生後端 RAII；註釋解釋 Why。禁止為相容未部署 checkpoint 維護重複實作。跨模組資料契約變更須說明影響、加測並版本化。

## 3. 執行規則

1. 先看 `docs/TEST_RESULTS.txt` 和實際原始碼；跑 `pytest -q -rs`，記錄設備、版本、測試失敗/跳過。
2. 每次一個邏輯工作組。先提交審核、架構、邊界條件、驗收方式，經使用者核准後實作（若已明確要求當版實作，依其核准範圍執行）。每次變更附單元/整合測試。不得將 smoke test、synthetic fixture、結構合法性與真實語意品質混為一談。
3. 任何新的訓練路徑必須檢查資料授權、來源、資產/語意家族隔離與訓練/驗證/測試洩漏。基準需固定雜湊、權重 revision、隨機 seed、解碼策略、硬體與 dtype。
4. 不得以規則解析、預期答案、測試集微調或人工後改結果冒充神經理解。API 失敗須拒絕提交並保留歷史。模型評估不可吞掉失敗樣本。
5. 任何畫質聲明必須有真實資料、對照組與實際光追渲染證據，任何效能聲明必須有端到端 profiler；未跑 CUDA/外部模型就明確標註。Renderer 的 proxy、幾何、材質同一版本，資產不可跨分支偷偷重寫。世界 ID 與歷史事件必須持久化。
6. 保留待研究欄位，不因小模型測試而刪除長期能力；不因原始願景而重新實作成熟的底層引擎。決策可以被新證據推翻，避免無限累積架構。

## 4. 優先工作（v0.8 未完成，先驗收再新增功能）

| ID | 工作 | 驗收 |
|---|---|---|
| SEM-008A | 真實教師蒸餾、Qwen LoRA/SFT、同 tokenizer 的參數尺度基準 | `quality-gate` pass；自由語意另列；資料拒絕率與 error taxonomy |
| APP-008A | 真实多通道 PBR 訓練、金屬平衡與重打光 | material reconstruction、生成品質、relighting 及盲測，不可只看 Loss |
| PHY-008A | MuJoCo 實機、自由根部和接觸、碰撞 proxy 對齊 | optional tests 不跳過，增加接觸穿模、能量誤差、長序列穩定性 |
| REN-008A | Mitsuba 實機、高品質資產、相同狀態多視角渲染 | 實際影像輸出、對照 reference、光源改變不改材質、畫質盲測 |
| MEM-008A | CUDA 峰值與延遲，標準 Accelerate/QLoRA 評估 | GPU 實測，記錄 CPU fallback、傳輸、VRAM、RAM、OOM；不預設自行寫串流 |
| GSC-008B | Event log 之上的多觀測者 commit/conflict、保守因果喚醒 | 同狀態兩相機一致，觀測順序/事件安全、region 索引驗證 |
| HUMAN-008B | 合法 glTF/rig 資產、皮膚 SSS/毛髮衣物 | 真人級資產的多視角、動態與物理對齊盲測 |
| NATIVE-008B | 幾何/語言/材質對齊，共享 World Token，跨專家梯度 | 消融證明聯合訓練有益；保留情緒專家獨立策略與硬約束 |

## 5. 開放研究

- 預訓練 MatLat 類多通道先驗是否優於自建 codec/flow？應比較同一資料與容量，注意其多視角、解碼與授權。
- 共享 3D/4D latent 是否可以同時支援可編輯幾何、動作與神經外觀？可與已驗證顯式 World state 並存，不用假裝全神經化。
- 更大場景的 registry retrieval、稀疏關係圖與長期因果狀態壓縮，避免 prompt 膨脹與全量快照。
- 何種物件可用統計狀態且不破壞歷史？觀測驅動細節承諾，避免因果已發生才隨機生成。
- 物件能量是虛擬帳本，非產生實體電能。資訊重用與計算節省須實測。
- 人物情緒是可模擬狀態，不聲稱主觀意識；策略蒸餾需與運動約束、記憶、外界事件閉環。
