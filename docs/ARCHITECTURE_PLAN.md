# GENESIS 架構與技術決策草案

> 唯一現行架構與路線見 [AL-1.2](ARCHITECTURE_LOCK.md)。下文衝突處已棄用（Deprecated），只供歷史追溯。

[回總計畫](../PROJECT_PLAN.md) · [G2 實施手冊](G2_IMPLEMENTATION_PLAN.md) · [需求總綱](REQUIREMENTS.md)

2026-12-15｜依 v0.10.1 原始碼盤點｜以下 ADR 均為提案，尚未實作或核准為新契約。

## 1. 選擇與取捨

建議採**模組化單體、可替換的計算後端、離線教師環境**。先在同一 Python 套件以型別介面劃分責任，世界寫入集中管理。讓模型工作可在隔離程序執行，避免持有世界鎖等待 GPU。需要跨機時沿用相同的請求與產物格式。初期維持現有 CLI、API、目錄與測試。

下表以 [pyproject.toml](../pyproject.toml) 宣告與實際模組為依據。版本區間沿用專案設定，部署時另鎖作業系統、Python、套件、驅動、CUDA、編譯選項與權重 hash。候選工具在測試前均無品質背書。

| 用途與需求 | 首選框架與理由 | 驗證與替換時機 |
|---|---|---|
| 編排與資料契約 R10、R13 | Python ≥3.10，建議 3.11 建首條可重建環境。Pydantic 2 驗外部輸入，內部 dataclass、Protocol 及明確依賴注入 | 量測大量資產的序列化與複製。過重則改批次陣列和資產引用，保留版本校驗 |
| 訓練與推理 R09、R14 | PyTorch 2.x，沿用 torch、DataLoader 與 Settings，權重和配置同版。CPU 小測與 GPU 訓練分開 | 以實測決定 AMP、梯度累積、activation checkpoint 或分散式。數值漂移、峰值與吞吐逐項回歸 |
| G2 幾何 R02、R04 | NumPy、SciPy、scikit-image、trimesh，加現有 PyTorch SDF／flow。沿用密集場作可追溯基準 | 薄壁、開放曲面或大範圍高解析度受限時，對照稀疏區塊、直接網格與連續場。保留同座標評估 |
| G1 語意 R03、R05 | Transformers、PEFT、Accelerate、lm-format-enforcer。Qwen3-0.6B／8B 沿用為學生與離線教師候選 | 同資料、相近容量比較自由語意及因果結構。量化為選配。拒絕與編譯失敗分列 |
| G3 外觀 R03、R11 | 現有八通道 PBR、Mitsuba 3 adapter 做正式光追候選。Reference 提供灰模診斷 | 先比固定 capture 和真實重打光，再以相同幾何對照神經材質或混合渲染。無法保身分則不升級 |
| G4 動態 R04、R07 | MuJoCo 3 adapter 作關節、接觸基準，Reference 作小型控制組。控制器輸入變長關節圖 | 形變或損傷無實測支持時標能力缺口，另試 FEM／MPM 或局部材料模型，逐項核對守恆與同步誤差 |
| G5 自主 R06、R07 | PyTorch 獨立情緒權重、共享策略權重與個體記憶。先模仿學習，再評估閉環強化學習 | 以規則及移除記憶等消融確認增益。若只會背腳本，回到感知與事件資料設計 |
| 世界 R01、R08、R10 | SQLite WAL、追加事件、關鍵影格、內容雜湊檔案。先做單寫入者及分支條件更新 | 用可重播的長歷史量測恢復及寫入。分片或其他儲存須通過相同衝突、斷電復原及分支測試 |
| 入口與驗證 R13、R14 | argparse CLI、FastAPI／Uvicorn、pytest／HTTPX、JSONL 和 SHA-256，沿用本地交付方式 | 所有入口呼叫相同服務。跨機需求出現後再評估佇列與遠端資產庫。避免在 HTTP handler 訓練或直接改表 |
| 效能 R12、R15 | psutil、PyTorch 記憶體統計與 profiler，既有 CMake／C++17 求交 | 先量測再移植熱點，C++／CUDA／Rust 須保留參考路徑與誤差測試。回退條件為同品質無效益或維護成本過高 |

環境分為核心與測試、幾何、語言、物理、渲染、外部教師。依需求安裝 extras，教師獨立鎖版與儲存。相同推理入口應可在沒有教師套件、權重或網路時使用本地學生與合法資產。互通格式先保留現有 OBJ、NPY、JSON，待需跨工具保留材質或骨架再做 glTF／OpenUSD 往返測試。

## 2. 邊界與執行路徑

```mermaid
flowchart LR
  UI["CLI / API / Editor"] --> APP["應用服務與預算"]
  APP --> PLAN["G1 意圖與約束"]
  PLAN --> RES["查詢 registry 或提出生成請求"]
  RES --> GRE["G2 提案、精修、硬檢查"]
  RES --> BIND["綁定定義、空間編譯"]
  GRE --> BIND
  MAT["G3 材質提案"] --> K["Coordinator 驗證與提交"]
  BIND --> K
  K --> DB[("資產、世界、事件、分支")]
  DB --> PER["依個體過濾感知"]
  PER --> AUT["G5 情緒、記憶、策略"]
  AUT --> CTRL["G4 控制與物理"]
  CTRL --> K
  DB --> SNAP["指定版本的觀測快照"]
  SNAP --> OBS["G3 相機、燈光、渲染"]
  OBS --> QA["獨立評估與輸出"]
```

外圍負責解碼與啟動。應用服務依賴 Protocol。引擎與模型實作介面，世界資料層不匯入某一教師、UI 或 GPU 套件。訓練工廠供給權重清單及評測資料，評測真值只流向離線評估器。每一步接受的幾何仍屬工作中的候選，完整驗證後才能發生一次世界提交。

### ADR-P01｜分開「創造形狀」與「使用形狀」｜G1/G2、R02–R05、R13

[planning.plan_schema](../genesis_lite/planning.py) 的 kind 由當下 registry 列舉，[Runtime.generate](../genesis_lite/runtime.py) 處理已存在的別名。[GeometryBackend.surfaces](../genesis_lite/world/geometry.py) 將既有物件轉為表面。[GRE](../genesis_lite/gre/integration.py) 另有網格生成與匯出。直接把 GRE 塞進 surfaces 會使觀測可能觸發新生成。

**建議的相容接法**

1. 先以明確控制請求驗證 `AssetIntent`。每筆只允許 `existing(kind)` 或 `create(spec)` 其一。現有 Plan 完全沿用。未知 kind、含糊指代與創造需求分開處理，拼字錯誤不自動啟動昂貴生成。
2. `GeometryGenerator.propose` 接受條件和預算，回傳不可變候選引用。單獨使用 `GeometryBackend` 查表面，將 [Runtime](../genesis_lite/runtime.py) 與 [planning](../genesis_lite/planning.py) 中直接建構 ReferenceGeometry 的位置逐次改成可注入。需要 joint_poses 的控制器另定窄介面。
3. `AssetResolver` 在世界副本加入已驗證的 Definition。將局部請求 ID 綁到 kind，重算尺度、AABB、支撐、碰撞可用性。再交原有 compile_plan 和 World 驗證。現有 on 關係只認特定水平盒面，未支持的曲面支撐要明示拒絕。
4. 產出一筆含新定義與物件的變更。多物件請求其中一個失敗，預設全組撤銷。只有明確要求建立新資產才走新流程。先通過命令與 E0/E1 測試，之後再蒸餾神經規劃器輸出新意圖並單獨評估。

**回退**保留舊 Plan、獨立 geometry CLI 及 rules.json 匯入。若新路線無法穩定解析，阻止該次提交，回報失敗階段與原因。

### ADR-P02｜資產能力與版本分離｜G2/G3/G4、R01–R04、R07、R11

[World v2](../genesis_lite/world/contracts.py) 中 Object.id、kind、Definition 已有分工。GRE 的 kind 由 field 與 prompt 導出，不能同時拿來當持久個體 ID、來源證明及完整依賴版本。[import_obj](../genesis_lite/gre/importer.py) 會平移縮放後體素化。新流程保留原座標變換，未定公尺尺度不得推定真實質量。

以下是擴充欄位草案，可先以旁附清單驗證。現有嚴格 schema 仍讀舊格式，未遷移前由 adapter 轉換。

| 契約 | 最小內容 | 驗證或失敗處置 |
|---|---|---|
| AssetIntent / GeometryRequest | request_id、局部物件 ID、來源模式、條件引用、必要部位與關係、尺度及座標、鎖區、seed、各階段預算 | 不合法條件、鎖區衝突或不支持的模態明示拒絕 |
| GeometryCandidate / RefinementTrace | parent_asset、field/mesh 引用、候選與模型 hash、座標變換、來源區域、分項分數、每輪決策、資源與停止原因 | 驗證數值、拓撲、鎖區、支撐與適用範圍。分離推理預測與離線真值 |
| AssetRevision | asset_id、revision、parent、內容 hash、原件與衍生關係、表示版本、單位、對應映射、能力及證據引用 | 同內容可重用，來源、加工方式及授權分開追溯。舊 revision 只讀 |
| EntityBinding | object_id、kind、幾何／材質／物性／碰撞／骨架版本、姿態與可選 agent_ref | 依賴不匹配就重建或拒絕。編輯一個實例需獨立綁定，禁止改寫所有共用實例 |
| ChangeSet / CommitReceipt | request_id、payload_hash、預期分支版本、tick、讀寫集合、因果父事件、patch、結果版本或拒絕原因 | 冪等、過期拒絕、重播核對。拒絕紀錄置於工作日誌，不污染已提交物理事件 |
| ObservationRequest | revision、tick、感測器、光源覆寫、畫面設定、細節承諾政策與版本 | 純觀測只能讀快照。影響物理或代理感知的修改回到世界分支 |
| ModelManifest / EvaluationReport | schema、相容性、訓練資料與權重 hash、環境、模型用途、失敗清單、成本 | 基底與附加權重錯配、來源不足、測試污染均停止晉級 |

**能力分項驗收。** 現版 GRE 保留 static visual。具 UV 或經驗證的世界空間映射才開放對應材質。碰撞代理須有同座標、尺度、外形偏差與接觸測試，動態另查質量、慣量和物性。關節驅動再驗 rig、蒙皮與限制。現有 World 已拒絕無碰撞體的 dynamic 物件，新流程也不可靜默把動態要求降為靜態。

| 編輯 | 必須失效或重驗 | 應保持 |
|---|---|---|
| 拍攝鏡頭、僅觀測的燈光 | 畫面與觀測快取 | 物件、物理歷史、幾何與材質 |
| 固有色、粗糙度 | 外觀與受影響的渲染。若可被代理感知，另走因果分支 | 未關聯的幾何與物性 |
| 壺口局部造型 | 區域網格、法線、映射、接縫、邊界盒、碰撞及依賴的接觸 | 物件身分、鎖定底座、舊版資產 |
| 質量、摩擦、關節、世界規則 | 從修改點重演受影響世界，重新產生後續接觸、感知與行動 | 原分支和未變的資產內容 |

## 3. 世界正確性優先的整合

### ADR-P03｜條件提交與可恢復歷史｜R01、R08、R10、R12

[Timeline.step](../genesis_lite/world/timeline.py) 推進 tick 時可以不改 head。[journal](../genesis_lite/world/journal.py) 雖已有資料庫交易，儲存時仍呼叫 dump 並逐筆掃描，讀取也載入全部歷史。[API](../genesis_lite/api.py) 有程序內鎖。未來非同步生成要防止舊結果覆蓋更新中的世界。

1. 請求讀取 `(world_id, branch_id, generation, head, tick)`，固定依賴清單。generation 是建議新增的單調計數，防止移開又返回同一游標後誤接舊請求。先以整個游標比對，衝突率過高才研究讀寫集合。
2. 在鎖外用副本執行生成、求解與驗證。產物放獨立 staging，限制檔案數、大小、路徑與陣列維度。驗證 hash，將不可變內容安全落盤再發布引用。相同 hash 並發時驗證既有內容，禁止覆蓋。
3. 在短交易內先查該世界、分支與 request_id 的收據。同 ID 同 payload 直接回原收據，異內容拒絕。比對預期游標，以條件更新保證只有一個寫入成功。將事件、資產引用、分支游標、收據一起提交。過期要求重新驗證或明確分支。
4. 提交後才發布新快照及通知。檔案與 SQLite 分屬兩個儲存邊界，交易前中斷可能留下無引用檔。恢復時以已提交索引為準，檢查所有分支、歷史、capture 及進行中工作後才清理孤立產物。已提交檔損壞則隔離並由可驗證副本復原。
5. 熱路徑逐步轉成追加新事件與稀疏關鍵影格。恢復時按分支祖先與 tick 找最近有效快照，順序套用後續事件。用全量路徑逐 tick 核對，保留完整重演，待因果依賴證明充分才做局部重演。

**先測最危險情況。** 同 head 不同 tick、同 tick 兩個競爭提交、回覆遺失再試、落盤後交易前中斷、交易後記憶體未刷新、分支共用資產、配額耗盡與取消。事件不得重複施加，舊歷史與新游標皆可恢復。初期保留同步單寫入，若新增協定失敗即禁用並行提交。

### ADR-P04｜一次決策、一份物理事實、多種個體解讀｜G4/G5、R06–R10

[PhysicsBackend.step](../genesis_lite/world/physics.py) 現回傳 World。[articulated](../genesis_lite/world/articulated.py) 和 [MuJoCo adapter](../genesis_lite/world/mujoco_backend.py) 都呼叫 decide/account。[Runtime.event](../genesis_lite/runtime.py) 另有情緒入口。新策略若直接疊加，可能重複決策或扣能量。建議先以記錄模式接觸原流程，再逐個後端移出策略責任。

| 時序 | 工作與權責 |
|---|---|
| tick t 開始 | 讀取已提交世界和到期訊息。按視野、距離、遮擋與感測能力建立各自 Observation。每個 agent 維持自己的記憶、情緒、信念與決策時鐘 |
| 決策與仲裁 | 到期策略產生 ActionIntent，控制層解決腳本、使用者與自主控制衝突，轉成可行 Actuation。被動物件只進物理 |
| t → t+1 | 求解器根據 actuation 執行子步，輸出狀態差、接觸對、位置、法向、脈衝、可用的能量與材料變化。缺量測的後端顯式標缺值 |
| 提交 t+1 | Coordinator 檢查事件順序、物理範圍與資產同步。相同接觸在不同子步保留來源並按定義聚合。物理帳與生物能量分別記錄 |
| 下一決策 | 各個體根據收到的事件更新情緒、記憶與關係，再選擇新目標或傳訊。訊息綁來源、接收對象、投遞條件、時間與因果 ID。已處理 ID 去重 |

舊 adapter 在切換前保有原決策，切換後由新層獨占，禁止兩者同時生效。分開保存決策頻率與求解子步。歷史重播讀取已提交動作與事件，避免再抽樣。反事實重演使用新分支、固定模型與亂數流重新決策。相同環境比對 hash，跨裝置或後端採預先界定的數值誤差與事件一致性，不能覆寫原歷史。

### ADR-P05｜可延遲的細節與不可延遲的因果｜R01、R03、R11、R12

保留 [cinema](../genesis_lite/cinema.py) 的 A 軌世界取樣和 [B 軌渲染](../genesis_lite/cinema_render.py)。現行 state_hash 排除 camera，identity_hash 涵蓋定義與部分物件屬性。未來另保存資產清單、求解器與觀測政策，避免將現有 hash 當完整因果證明。

- **先按需處理無因果的微細表面。** 使用物件座標、資產版本、區塊、模型 hash、seed 與政策作快取鍵。畫面解析度改變時重查同一空間，交界重疊採樣並驗接縫。快取淘汰不能刪掉已承諾細節。
- **政策 O** 以共同約束及固定亂數導出細節，測相機 A→B、B→A 與並發結果一致。**政策 H** 允許首個合法觀測決定細節，記錄勝出請求與版本，後續及重播必須服從同一承諾。兩者分開報告。
- **保守喚醒。** 若未知細節可能影響碰撞、遮擋、代理感知或能量，先求可信界限。無法排除影響就具體化或明確停止該步，不能只以鏡頭可見性剔除。與全量更新比較離屏事件、資源與首次觀測延遲。
- **長世界。** 先量測完整 JSONL、journal 的每分鐘增量、恢復 p95、峰值 RAM。出現瓶頸後比較關鍵影格加差分、區域索引與內容重用。單獨取樣不可遺失兩幀間的重要接觸。

## 4. 實施邊界與架構回退

| 先後 | 最小改動範圍與驗證 | 回退 |
|---|---|---|
| 1 | 只在 GRE 評測與測試加入可選追蹤，驗證開關不改輸出。保留既有權重及 CLI | 關閉追蹤，重讀舊報告 |
| 2 | 以固定 Definition 驗證副本編譯和條件提交，再接通合格的 GRE 候選。新增介面採建構注入 | 回舊同步入口與靜態匯入 |
| 3 | 新 schema 先用副本轉換 World v2、Timeline v8、新舊 capture，逐分支核對狀態、資產、時間與引用 | 保持原件唯讀，停止新寫入並回切原讀取器。已產生新歷史需保留獨立版本 |
| 4 | 求解器先輸出診斷事件，再接個體決策，最後引入延遲與增量排程。每次只改一項 | 回固定步、全量更新、已驗證後端。保留所有失敗軌跡 |

通用 guard 包含模型輸出只作資料、拒絕非有限值、限制解析及解壓大小、解析後路徑不得離開資產根目錄、符號連結與 hash 檢查、可信格式載入、合併參數與暫存記憶體預檢。對外服務擴展前另行審核權限與資源隔離。以上是後續驗收項，未宣稱現有路徑已全面符合。
