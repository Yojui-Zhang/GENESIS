# Project GENESIS — Agent.md

> Autonomous Generative World Architecture（自主生成式世界架構）  
> 版本：v0.4.0 — Native Unified Expert Model & Multi-Teacher Distillation  
> 日期：2026-12-14（Asia/Taipei）  
> 狀態：終局原生模型選型與實作規劃；所有新增設計及門檻均為待核准提案，尚未實作或測量。  
> 基礎：發起人原始構想、GPT v0.1.0（Agent.md）、Neon 提供之 v0.2.0（附件 project_genesis_agent_md.md，正文標示 Gemini）。  
> 用途：可獨立閱讀的長期研究綱領、架構契約、實驗設計及 AI Agent 接手指引。

## 0. 交接摘要：先讀本章

GENESIS 不是另一個以 prompt 直接生成像素的影片模型，也不是自製 Blender 或遊戲引擎。目標是建立能持續存在、精準編輯、獨立演化與多視角觀測的生成式世界，並在可比較的視覺品質下改善控制成功率、長時間一致性及重複製作成本。最終探索原生世界模型、物件自主性及運算生態系。

**本版的明確結論：以原生統一專家模型為主線，而非以混合引擎整合作為最終產品。** §15 是 v0.4 的終局架構、蒸餾、資料、訓練、硬體與驗收規格，優先於其他章節較早的暫定建議。既有引擎與獨立教師是資料工廠、強基準及可替換備援；原生世界表示、模型專家與蒸餾從研究起始即納入，不能再延後至最後階段。保留 v0.3 的 GSC、VPA、風險優先驗證與世界一致性約束。

下一步 GEN-000：審查實際 repository、硬體、模型與資料授權、教師可取得性、共享世界契約及目標品質/資源預算；提出 §15 的 T0–T1 實驗與教師對照規格，取得核准再開始實作。既有 §11 垂直切片是原生專家和強教師的共同測試，不是最終產品選型。未核准不得下載大型權重或訓練。沒有 repository 不得假設已建立。

標記：`VISION` 原始願景；`PROPOSED` 待核准架構決策；`HYPOTHESIS` 可證偽假設；`OPEN` 開放研究；`CONSTRAINT` 硬限制；`VERIFIED-REFERENCE` 外部文獻/官方文件支持的有限事實；`MEASURED` 必須附實驗結果才可使用；`SUPERSEDED` 舊提案已被本版建議取代。文件提出的頻率、門檻、樣本與工作順序皆為設計起點，不是實測。

## 1. 原始願景：不得因 MVP 縮小而遺失

1. L1：輸入文字、參考圖或影片，先理解姿態、動作、場景、材質與風格；由推理模型或新型生成模型粗建幾何、分步精修，另由生成模型提供材質、皮膚與外觀，最後配置光影及攝影機，產生超擬真影像。
2. L2：場景及物件持久化，固定身分、幾何、動作、材質與時間，允許逐幀修改、分支回溯、多角度拍攝與長片製作，避免每次修改全部重抽。
3. L3：物件各自擁有狀態、感知、記憶與適當的行為策略，提交意圖予中控；世界物理、時鐘、衝突與互動由共同規則仲裁，再回饋各物件，形成能獨立於相機演化的世界。
4. L4：透過因果重要性、觀測需求、資訊回饋、共享權重與資源配額降低邊際運算需求，探索自主演化世界、原生統一模型，以及可能的新型運算方式。

原始靈感包含高階 GPT 推理/建模能力、GPT Image、Z-Image、Seedance、MiniMax 等。品牌、版本、排名及閉源內部架構不是研究前提；不可假定現有生成模型皆為純 Diffusion、完全不可控或無法編輯。生成式影像也可能利用 Flow Matching、autoregressive 或混合架構。

發起人提出的薛丁格的貓類比：未觀測時不必完整具體化世界細節。此為計算與資訊表示類比，非量子測量、真實疊加態或意識造成世界存在的主張。遠期可以研究量子、可逆或其他運算形式，但先決條件是找出有明確加速假設的子問題，不將其納入初期硬依賴。

核心轉變：**從生成世界的觀測結果，轉為建構、維持與演化世界，再輸出觀測結果。**

## 2. 跨模型意見與本版獨立裁決

### 2.1 初版 GPT 的有效部分與不足

保留：唯一邏輯提交權威、世界與觀測生命週期分離、資料契約、硬/軟約束分離、事件與快照、獨立驗證、資源與熱力學界線、共享代理權重、分階段研究及可回溯決策。

修正：初版以無 AI 的 CPU 世界核心作為前兩階段主線，將視覺風險延後；預設 2D 神經渲染居末端；將因果排程與延遲生成混成同一研究貢獻；成本範例容易被誤讀為實際優勢。純 CPU 小測試仍有用，但只是短小的控制組與 invariant 測試，不是主要里程碑。

### 2.2 v0.2.0 評析與 v0.3.0 決策

| ID | v0.2.0 建議 | 本版裁決與具體限制 |
|---|---|---|
| REV-01 | 不重造引擎，OpenUSD + 成熟物理/渲染後端 | 採納。OpenUSD 表達資產、場景與非破壞性覆寫；不等於交易資料庫、模擬求解器、事件日誌或完整快照。保留薄的 GENESIS coordinator，而不是重寫 ECS/渲染器。 |
| REV-02 | 由 screen-space 轉為 world-space appearance | 採納主線，但不同意「徹底解決」或「100% 跨視角一致」的保證。3DGS 的視角相依外觀、光照混入、遮擋與動態形變仍可能出錯。2D/影片生成保留對照組、藝術特效或受限補強。 |
| REV-03 | 普通 LOD、休眠不是創新，聚焦 Deferred Generative Collapse | 採納並加嚴。逐視角紋理生成與回投影已有研究；新增價值須來自持久化承諾、觀測順序、因果安全、資源上限的聯合可驗證機制，而非名稱。 |
| REV-04 | 每次輸出若重跑重模型就無法攤銷 | 採納風險，不採納絕對不可能的說法。重型轉換可能仍減少重試或重用中間計算；須同品質、同任務成功條件實測，不能預定交叉點。 |
| REV-05 | Risk-First 垂直切片先驗證生成品質與結構一致性 | 完全採納。首個 POC 必須包含真實 AI 生成，而非只展示現有引擎可渲染。時間/資源依實際設備與模型可用性決定；不承諾兩週完成。 |
| REV-06 | 外觀編輯局部重算；因果編輯完整向前 rollout | 採納保守預設，但按依賴而非欄位名稱分類。打光可能影響代理感知、顏色可能是控制訊號、材質可能影響摩擦；反之只換鏡頭通常不需模擬重算。 |

來源：v0.2.0 §3.1–3.2。以上為本版獨立裁決，不是外部文獻已證明的結果。v0.1 的歷史路線與 v0.2 的五項批判不得在後續交接時消失；本文件保留兩者實質內容，以 v0.3 提案為目前主線。

## 3. 研究定位：不要把產品整合誤當成學術突破

[PROPOSED] 將 GENESIS 分為相互獨立、可各自失敗的三個研究軸及一個長期整合目標：

| 研究軸 | 核心問題 | 可交付價值 | 優先序 |
|---|---|---|---|
| A：Persistent Generative Appearance | AI 生成的外觀能否寫入世界空間並重複編輯、渲染，維持身分及結構？ | 可控影像/影片工具 | P0 |
| B：Generative State Commitment（GSC） | 未具體化細節能否依觀測與因果需求增量生成、原子承諾、跨觀測保持一致，且比全量生成更划算？ | 研究候選核心 | P0，在 A 的首輪證據後進入 |
| C：Semantic–Physical Alignment & Autonomous Agents | AI 生成資產能否對齊碰撞與動態屬性，代理能否安全提交意圖並長期穩定演化？ | 可互動世界及合成資料 | P1 |
| D：Resource-Aware Native World Model | 可否學習統一表示及動態運算策略，降低外部工具依賴與運算成本？ | 長期原生模型 | P2 |

A 單獨成立可形成工具型成果，即使 B 或 C 失敗也不必放棄整案。B 若無實測增益，降級為一般資產快取與 LOD，而不是以新名詞維持研究主張。C 不要求每一個物件有 LLM。D 不應先投入大型訓練。**目前沒有證據足以宣稱研究原創性、專利性、超越 Seedance 或取代所有 Diffusion。**

## 4. 世界狀態架構：薄控制層＋可替換資料/運算後端

本章保留 v0.3 的資料契約與控制原則，描述 A 基準與 B 內部責任邊界；終局原生 B 的實際模型計算圖及訓練以 §15 為準。

### 4.1 總體架構

```mermaid
flowchart TD
    IN[文字／圖片／影片／明確控制條件] --> PLAN[Scene Planner / Intent Compiler]
    PLAN --> GEO[Geometry and Motion Experts]
    PLAN --> APP[World-space Appearance Expert]
    GEO --> STAGE[Candidate Patch / Staging]
    APP --> STAGE
    AG[Autonomous Policies / Memory] -->|Typed Intent| COORD[GENESIS Coordinator]
    STAGE -->|Validate and Commit| COORD
    COORD <-->|Steps / Checkpoints| PH[Existing Physics Backend]
    COORD --> MAN[Revision Manifest / Event Journal]
    MAN --> USD[Scene and Asset Representation / USD candidate]
    MAN --> RT[Runtime Snapshot / Solver State / Agent State]
    MAN --> ART[Immutable Asset and Appearance Store]
    MAN --> OBS[Observation Planner / GSC Requests]
    OBS -->|Unresolved Detail Request| APP
    OBS -->|Committed Read-only Revision| REN[World-space Renderer / PBR or Neural]
    REN --> CHECK[Structural and Visual Validator]
    REN -. optional transfer .-> POST[Bounded Screen-space Renderer]
    POST --> CHECK
    CHECK -->|Valid output| OUT[Image / Video / Sensors]
    CHECK -->|Rejected / Report| STAGE
    COORD -->|Observations and outcomes| AG
```

世界建構、世界演化、觀測三條流程分離。渲染器不能暗中寫回幾何或行為狀態。若觀測需要新增細節，應經過 GSC 提交新 revision，再以新 revision 渲染，而不是讓任一相機自行改造世界。最初不需要圖中所有模組；垂直切片只實作能完成實驗的薄層。

### 4.2 權威狀態不是單一檔案

[PROPOSED] 權威性定義在邏輯 revision 與提交協議，不要求所有資料塞入 OpenUSD。`WorldRevision` 對應一組不可變引用：

- Scene/asset：階層、物件識別、靜態幾何、材質、骨架、相機、燈光、時間樣本；優先以 OpenUSD 評估組合與互通。
- Runtime：tick、位置、速度、solver 完整 integration state、控制器、隨機數狀態及必要環境狀態；由物理後端處理，快照另存。
- Generative state：未解析區域、約束、候選與已承諾外觀版本；高維 latent、貼圖、3DGS blob 可採內容定址的 sidecar。
- Agent/causal state：policy 版本、記憶、目標、意圖、事件及資源配額；與渲染資產分離。
- Revision manifest：revision ID、parent、branch、tick、scene/asset/runtime/detail hashes、schema/model versions、provenance。世界核心是唯一提交權威，而不是每個子系統各持一份可任意變更的真相。

OpenUSD 的 layers、variants、time samples 與 composition 有助非破壞性編輯；不原生保證多寫者交易一致性、事件回放、物理積分器還原或所有引擎能理解自訂神經材質。[R1–R3] 外觀 sidecar 與引擎映射需實測。不要在每個 physics tick 寫整份 USD；初期按實驗所需時點匯出。

### 4.3 最小資料契約（草案；不是現存 API）

```text
WorldRevision(id, parent, branch, tick, scene_ref, runtime_ref,
              detail_index_ref, event_range, schema_version)
Entity(id, semantic_type, transform, geometry_ref, collision_ref,
       appearance_ref, rig_ref, physical_params, policy_ref)
Patch(base_revision, entity_id, domain, allowed_fields, preconditions,
      candidate_ref, provenance, budget)
ObservationRequest(revision, camera, tick, resolution, detail_budget)
Intent(agent_id, tick, action_type, target_id, bounded_parameters)
RenderReceipt(revision, camera, renderer_version, input_refs, output_ref)
ValidationReport(candidate_id, hard_results, soft_scores, failure_reason)
```

強制 invariant：穩定 ID（不以名稱或可變 USD path 當唯一身分）、SI 單位及明確座標系、相機內外參與色彩空間、有限數值、合法尺度、權限與資源上限、版本相容性、所有引用可解析。每個 entity 的幾何、碰撞、外觀及骨架須有可驗證的共同座標/變形映射；允許簡化但必須量測誤差。

同一 revision 下，多相機讀同一 committed state；平行生成只能提出候選。提交使用 base revision + compare-and-swap 或單寫者序列化；衝突時拒絕或重新驗證，不做最後寫入者任意覆蓋。MVP 可用單程序及原子 manifest 替換，不先開發分散式交易系統。取消、OOM、崩潰後不得留下半提交狀態。分支共享不可變資產、不同 revision 記錄差異，回收前檢查所有引用。

## 5. 生成式建構與渲染：先生成資產，再決定如何拍攝

### 5.1 生成流程與可控性

1. Planner 將輸入拆成物件、關係、必須遵守的條件、可調參數與未知區域。單張圖不可唯一確定真實幾何、材質或光照；未知背面是合理推斷而非重建真值。
2. 依物件類型選擇程序式/參數化模型、現成資產、3D 生成模型或多視角重建；不必每次呼叫大型模型。從粗幾何到精修，以尺寸、輪廓、拓撲、可用 rig、碰撞等任務條件驗證，限制最大迭代與成本。
3. 外觀優先在 UV/物件局部座標/表面 latent 或可變形神經場中生成及固化。材質可包含 base color、normal、roughness、metallic 等；皮膚、毛髮、SSS、透明材質另作專家，不在第一版全量支援。
4. 光影、攝影機、色彩管理及動作獨立控制；定義可硬鎖的 Style Profile（色調曲線、曝光、白平衡、鏡頭、材質參數等）與只能軟約束的美學語意。不要宣稱自然語言風格可完全硬定義。
5. 驗證後提交 revision。渲染前可查詢未完成細節；超過預算則使用已核准的低精度版本或標記失敗，不能靜默生成不一致畫面。

### 5.2 三條路徑要競爭，不是把所有模型疊在一起

| 路徑 | 實現 | 優點 | 缺陷/適用情境 |
|---|---|---|---|
| P：Mesh + 生成式 PBR/UV + 傳統渲染（首選 MVP） | 生成紋理固化，Cycles 等渲染 | 編輯、物理對齊及光照分離較容易測試；資產可跨鏡頭重用 | 低品質幾何與材質會暴露 CG 感，細髮/皮膚/複雜反射困難；光追不必然便宜 |
| G：3DGS / 可學習外觀場 / Neural Shader | 靜態或物件局部外觀場；必要時配碰撞 mesh | 細節及視角外觀有潛力，某些場景渲染高效 | 3DGS 不等於完整表面、可重打光 PBR 或可動畫 rig；視角相依、遮擋、物件邊界、動態及光照變更需額外測試 |
| T：受約束 2D/Video Transfer | 基準 RGB、深度、normal、mask、motion、相機資訊等條件 | 開放域視覺先驗強，可能在毛髮、水、氣氛或特殊風格補足 | 可能改物件、閃爍、跨視角漂移；高成本。只在需要時用，獨立驗證，不能自動改寫世界 |

P 為第一輪主線；T 為同時或緊接的對照組，G 為受同一契約約束的競爭分支，視硬體和實驗結果選擇，不一開始同時維護三套重型工具。2D diffusion 也可用在生成世界資產的中間步驟（例如回投影至 UV），而非只能做螢幕後製。[R4–R8] G-buffer 可用來提供控制或驗證，並非所有路徑必經重型 diffusion。

### 5.3 視覺與物理對齊（VPA）

對同一物件維護 `render geometry / collision proxy / appearance / semantic identity / motion rig` 的對應。生成外觀不能偷偷增加有碰撞意義的結構。若 AI 產生把手、尖角、可握持物件等具互動意義的內容，須提升到 geometry/affordance contract，再經物理驗證及因果重播。質量、摩擦、剛性不能僅由外觀推導成真值，需明確先驗、測量或使用者指定。

## 6. 核心研究：Generative State Commitment（GSC）

### 6.1 與 CDLWM、薛丁格概念的關係

本版將原 CDLWM 拆成兩個正交機制：Causal Scheduler（哪些已存在狀態必須更新）與 GSC（哪些未確定生成式細節需要具體化）。LOD、physics sleeping、broad phase、lazy evaluation 是成熟工程手段；不單獨宣稱創新。v0.2.0 的 Deferred Generative Collapse 保留作為概念名稱，但正式工程用語採「生成式狀態承諾」，避免暗示真正量子坍縮。

以樹為例：樹的 ID、位置、碰撞範圍、是否倒下及影響房屋等事實必須維持；不影響事件的樹皮毛細紋理可延後。第一次近觀測生成樹皮之後，下一台相機要讀同一細節資產，而不是重新猜測。若某樹枝會影響遮擋、碰撞、代理決策，就不能簡單當作純外觀延遲。

[HYPOTHESIS] GSC 在具有多次觀測及部分未曝光資產的任務中，可將未承諾細節增量生成至世界表示，同時控制順序偏差、已承諾狀態漂移與總成本。**既有 TEXTure、Text2Tex、TexFusion 已涉及逐視角生成、回投影與共享紋理，因此只證明第一次觀測時生成材質完全不足以主張原創性。** [R4–R6]

### 6.2 細節狀態機與承諾範圍

```mermaid
stateDiagram-v2
    [*] --> Unresolved
    Unresolved --> Requested: observation or causal need
    Requested --> Candidate: bounded generation
    Candidate --> Validating
    Validating --> Committed: legal atomic commit
    Validating --> Rejected: constraints / budget fail
    Rejected --> Requested: bounded retry
    Rejected --> Unresolved: rollback / coarse fallback
    Committed --> Committed: reuse / same-revision observation
    Committed --> Candidate: explicit edit or refinement in new revision
```

`DetailRecord` 包含 entity ID、穩定的 surface/region key、尺度/LOD、依賴與約束版本、生成器/模型版本、seed/必要上下文、coverage mask、置信度、因果分類、資產 hash、提交 revision。具體化前可保留生成先驗或 procedural descriptor，不必真的儲存完整高維機率分布；僅保存 seed 不足以保證跨版本/硬體重現，承諾後要持久保存實際生成產物。

承諾的區域不得被相機 B 為了畫面好看而任意重寫。允許顯式精修建立新 revision，舊 revision 繼續可讀；多解析度以表面座標與頻帶規則維持一致。若重拓撲使區域 key 失效，必須遷移、重新驗證或標記新分支，而不是誤認為舊資產仍適用。

### 6.3 觀測順序問題：兩種語意不可混用

- Policy O（順序獨立，優先研究）：固定區域 key、父 revision、模型版本、seed 與預先指定的局部上下文；多視角候選聯合或規範化排程，提交同一共享表示。即使如此，鄰近區域的條件依賴、生成順序與 GPU 非確定性仍可能導致差異，必須用 AB/BA/同時觀測實測，不能只靠固定 seed 宣稱成功。
- Policy H（歷史承諾，務實 fallback）：允許首次合法觀測影響未確定細節的具體結果；記錄觀測順序、取樣與實際產物。不同歷史分支可不同，但同一分支提交後必須一致。不可把 H 的可重播誤報成 O 的順序無關。

A/B 相機同時提出重疊請求：初期合併為同一批次、先檢查已提交區域，再由單寫者提交；候選過期必須重基底或取消。避免某視角先鎖定錯誤細節造成永久接縫。衝突處理可探索 joint generation、overlap optimization、局部一致性求解，需記錄代價。

### 6.4 因果安全與觀測無副作用

將屬性區分 `causal-critical`、`appearance-only`、`unknown-dependency`（保守按因果處理）。外觀若被代理作為決策輸入，或影響光學感測、陰影、反射、物體操作，可能變成因果狀態。觀測可以請求生成，但不得改寫已發生事件、物理位置、質量及身分。若細節與既有歷史矛盾，拒絕、保留抽象狀態或由發起人明確分支重算；不可倒填歷史。

Causal Scheduler 必須考慮相互作用、速度界限、可能碰撞/事件、遠距通訊與環境，而非只看攝影機距離。無法保證安全時喚醒、縮小時間步長或回退全量模擬。初期不建立一般因果依賴圖求解器；先以對照實驗確認是否值得。

### 6.5 GSC 的可證偽目標

比較 Eager（全量生成）、Independent（各視角重新生成）、Progressive（既有逐視角回投影/快取策略）與 GSC（承諾、衝突處理、因果檢查、預算排程）。同模型、資產、解析度、生成預算及視角分布。若 GSC 只優於無快取的弱對照、卻不優於 Progressive，不得宣稱新增演算法收益。測量首次觀測延遲、重訪延遲、已承諾區域 drift、順序差異、覆蓋率、接縫、生成次數、儲存與總成本。

## 7. 逐幀編輯與時間演化

世界 tick 與影片 frame 分離。每幀可查詢快照或插值；改動發生於明確 tick、branch 及 revision。插值結果不是新的物理真實狀態。可在相同已模擬世界中換鏡頭及重新輸出。

| 編輯類型 | 預設策略 | 例外 |
|---|---|---|
| 純觀測（鏡頭、輸出色調、非互動濾鏡） | 不重跑物理；重新渲染 | 若相機同時是代理感測器，須檢查因果依賴 |
| 外觀（貼圖、光影、微表面） | 新 appearance revision；重渲染所有受影響觀測 | 反射、陰影可能全畫面變動；顏色可能影響代理決策，材質可能包含物理摩擦 |
| 因果（位置、速度、質量、力、代理意圖、碰撞） | 由最近合法 checkpoint 回放至編輯點，向前完整 rollout 至目標時間 | 局部重播僅在有可靠依賴界限且通過對照測試時才啟用 |

快照不能只保存變換矩陣：包含求解器 integration state、必要 warm-start、控制輸入、事件順序、RNG 及代理記憶。可重播不表示跨版本/硬體 bitwise 相同；同版本同平台可要求更嚴格重現，跨環境使用任務容差與事件一致性。[R9] 模型輸出、外部 API 結果亦要記錄，不可在重播時默認重新抽樣。分支原歷史不可覆寫。

## 8. 自主物件、中控與世界數學模型

世界狀態可抽象為 W_t = (O_t, R_t, E_t, D_t)，分別為物件、關係、環境與生成式細節承諾。物件 i 由局部感知 o_i、狀態 s_i、記憶 m_i、目標 g_i 產生意圖 a_i = policy(s_i, m_i, o_i, g_i)。世界核心驗證 A_t 並依物理求解器及規則轉移 W_{t+dt} = Phi(W_t, A_t, dt)。觀測 I = Render(W_revision, camera, t)。這些是介面抽象，不暗示已有數學完整模型。

能力分級：靜態物件只保存狀態；剛體由 solver 更新；植物及環境採低頻/事件模型；動物可用輕量 policy；人類代理可按需呼叫 LLM、具局部記憶與目標。共享權重及 batch 推理，不共享私有狀態。自主決策不等於意識或自由意志。

`Sense → Decide → SubmitIntent → Validate/Arbitrate → Physics → Commit → Feedback`。代理不直接修改世界、任意執行程式、存取其他代理私有記憶或新增自身資源配額。相同物件的排他所有權由世界仲裁；超時以安全 no-op、規則策略或明確拒絕處理。先測兩代理爭取一物件，再測遮擋、失效、外界干預、長時間資源耗盡。物理時間與推理時間解耦，使用 deadline 與 queue/backpressure。分散式中控只有在 profiling 證明單寫者瓶頸後考慮。

## 9. 資源循環：可實現的運算生態系

區分三類：虛擬世界的能量/養分/貨幣等守恆或來源規則；實際 CPU/GPU/RAM/儲存配額；實體供電與熱能。地球的物質循環依賴外部太陽能並向外散熱；虛擬能量不能抵銷 GPU 電耗。Landauer 原理的 k_B T ln 2 是理想不可逆單 bit 抹除的最低能量尺度，不是每次模型推理的功耗公式；量子或可逆運算不意味無能耗。

可研究：共享路徑/環境知識、資產重用、內容定址快取、計算結果重用、低頻統計演化、共享模型權重、batching、閒置配額歸還、蒸餾重複行為。知識必須具來源、版本、適用域和失效條件；不能把某代理的猜測直接升格為全世界真值。快取/資訊回饋可能增加儲存、驗證與排程負擔，須比較淨收益。閉環訓練需獨立真實資料和可信物理檢查，避免自我生成錯誤累積。

多時間尺度示例：物理 60 Hz、動作 30 Hz、行為 2 Hz、長期規劃 0.1 Hz、植物生長低頻；不是通用頻率，也不意味 FLOPS 等比例降低。若一個低頻物件即將參與關鍵事件，須提前喚醒。實驗比較全量與 adaptive；以事件漏失、誤差、延遲及總成本評估。

## 10. 與主流影片生成競爭：以任務而非單一畫質分數定義勝負

[HYPOTHESIS] GENESIS 最有機會先在固定角色/場景、反覆修改、多視角、可控動作及長期資產重用獲得優勢。對於單次五秒開放域短片、抽象藝術、複雜流體與毛髮，直接影片生成仍可能較快、更自然。不能假定結構精確即代表超擬真，也不能用高畫質掩蓋結構錯誤。

成本以完整任務為單位（包含失敗、重試、人工、資產生成、初始化、驗證、儲存及必要模擬）：

```text
C_G(N) = C_setup + C_assets + C_initial_commit
       + sum_i(C_new_detail_i + C_sim_i + C_render_i + C_edit_i
               + C_validate_i + C_retry_i + C_human_i)
       + C_storage + C_maintenance
C_B(N) = C_setup_B + sum_i(C_generation_i + C_edit_B_i
                          + C_validate_B_i + C_retry_B_i + C_human_B_i)
```

比較前固定任務、輸出數與品質門檻；失敗案例計入成本並報告完成率，不能只比較挑出的成功作品。單位可為 GPU-seconds、wall time、Joule、API 費用及人工分鐘，分別報告；若要合併貨幣成本，先定義價格及折舊假設。未觀測到商用 API 的 FLOPs/電耗就標記 N/A。首個輸出成本與 warm rerender 成本分開；同一場景換攝影機、換光、換材質、改動作需分組。

簡化線性假設：兩方的固定成本分別 F_G、F_B，每次成功輸出平均邊際成本 c_G、c_B。若 F_G > F_B 且 c_G < c_B，則 N > (F_G - F_B)/(c_B - c_G) 後 G 才可能較便宜。若 c_G >= c_B，且固定成本更高，沒有正向成本交叉點。實際隨新區域、新材質、解析度及場景變更而變，不一定線性。

例（純假設，非 benchmark）：F_G=400、F_B=0、c_B=100。若 P 路徑 c_G=35，嚴格優於 B 的最小 N=7；若 T 路徑 c_G=110，永遠無正向交叉點；若重試差異讓 B 的實際任務成本大幅增加，結果可能再次改變。不得把示例當成已證明 7 次可回本。

**替代條件**：在指定工作流中，硬性控制/一致性達標、視覺品質達預先設定的非劣門檻、完成率不下降，且至少一項重要指標（編輯成功率、總成本或人工工時）具有可重複優勢，才能宣稱該工作流有替代潛力。不能外推至所有影片生成。若視覺品質未達標，仍可作為可控訓練資料或 previsualization，但須明確改變產品定位而非偷換驗收指標。

## 11. 第一個垂直切片 GEN-001：Risk-First MVP

### 11.1 研究假設與範圍

主問題 H1：以真實 AI 生成外觀寫入固定三維資產，是否能在多視角、重訪及修改下，比直接生成/逐視角重繪更可靠，同時保有可接受的視覺品質？

首輪選取可控的室內產品/道具場景：桌面、具不對稱圖案的陶瓷杯（含把手）、木質或金屬物件、非目標背景、兩個主要鏡頭及一個保留鏡頭。杯的把手和標記可以測幾何、遮擋、紋理與身分；至少保留一種較難材質/反射及一次改光測試。不得只用光滑紅球、對稱物件或手工完美材質證明 AI 生成有效。初期用合法已知幾何，讓生成外觀品質成為獨立變因；另一實驗再將幾何替換成生成資產測 VPA。真實 PBR 資產為上限參考或校準組，不可算成 GENESIS 的 AI 成果。

固定攝影機內外參、解析度（建議從 512 或 768 級別開始，依資源核准）、色彩管理、場景尺度及輸出時長。首個影像測試先靜態，再以同場景生成數秒短片/轉台鏡頭檢查 flicker；無需先建立完整自主世界或物理重播框架。

### 11.2 對照組（初期最少 B、P、T 或明確記錄 T 不可用）

| 組別 | 任務與功能 | 目的 |
|---|---|---|
| A | 強可用的直接 image/video generation，允許其原生參考圖、編輯、seed/多鏡頭控制 | 真實產品對照；API 不可用時標記 NOT RUN，不宣稱擊敗商用模型 |
| B | 已知 mesh + 已知合法 PBR 或簡單基準材質 + 同 renderer | 校準相機、量測與渲染品質上限；不是生成式主張 |
| P | 同 mesh + 真正 AI 生成的 UV/材質，持久化後渲染 | 首要實驗路徑 |
| T | 同 mesh 的 depth/mask 等條件式 screen-space transfer | 視覺品質與結構漂移對照；不假定逐幀執行 |
| G | 同一場景的 3DGS/神經外觀候選（可選） | 僅在環境適合或 P 暴露擬真缺口後投入 |

B/P/T 需共享相機與可用幾何，A 只提供其原生介面可接受的等價參考及任務目標。不可聲稱所有組別擁有相同內部資訊；記錄可見條件差異。比較兩種實驗：固定同一生成資產的後續編輯（測架構）與從等價使用者輸入開始（測端到端系統）。

### 11.3 任務矩陣

| ID | 操作 | 主要檢查 |
|---|---|---|
| T01 | AI 生成杯子外觀，A→B→A，重啟後再次 A | 已承諾 asset hash、物件標記、重投影、視覺品質、重訪成本 |
| T02 | 只改杯子顏色/材質，固定其他場景狀態 | 非目標狀態 diff、實際編輯成功率、合理反射及陰影變化 |
| T03 | 物件平移或旋轉、由保留鏡頭觀測 | 幾何位置、遮擋、可辨識身分、畫面漂移 |
| T04 | 光源方向/強度變更 | 光照可控性、貼圖是否烘焙原本陰影、外觀漂移 |
| T05 | 短時間連續攝影或物件運動 | 時間連續性、光照/遮擋變化與閃爍、速度 |
| T06 | 同任務重複 1/5/10/20 次修改或換鏡頭 | 冷/熱成本、成功率與交叉點；先執行小規模，再擴充 |
| T07 | 生成模型候選失敗、超時或非法 patch | 不污染已承諾 revision、可診斷錯誤、受限 retry/fallback |

先以至少 3 個合法資產 × 3 個生成 seed 作探索性試跑（依資源核准）；正式結論須擴充至未見物件類別、更多種子及多種光照、視角、場景。以資產/scene 為獨立取樣單位，不能把同一影片數百幀當數百個獨立樣本。設定訓練/調整場景與保留測試場景；固定模型版本與重試預算，保存所有失敗結果。

### 11.4 量化門檻草案（核准前須校準，不能事後改成剛好通過）

| 指標 | 初步要求 / 測法 |
|---|---|
| 狀態合法性 | 所有 hard invariant 必須通過；鎖定欄位、引用及非目標 entity state 變更數 = 0；不等於所有非目標像素不變 |
| 持久性 | 重訪同 revision 的 committed asset hash 100% 一致；跨相機 RGB 不要求相同；重啟後版本可讀 |
| 結構 | 同相機的已知控制投影對照：初步 mask IoU ≥ 0.95、可見標記平均重投影誤差 ≤ 2 px（固定 512 級尺度示例）；T/A 若無 GT 則採獨立標註/估計並報告不確定性 |
| 視覺品質 | 隨機盲評；相對預定強 baseline 的視覺品質偏好率以 50% 為中心，暫定非劣界線 40%，以信賴區間下界判斷；樣本不足只作探索結果，不宣稱非劣 |
| 跨視角/時間 | 利用共同可見表面、GT depth/相機重投影及 occlusion mask；同光照下比較 albedo/特徵；視角相依反射需另外判斷。時間用對齊後殘差/flow consistency 加人工審查，閾值在 pilot 校準後鎖定 |
| 編輯 | 控制成功率先以 ≥90% 作探索門檻；明確描述成功條件及容差；失敗不刪除。正式優勢需與 A/T 的配對任務及置信區間比較 |
| 成本 | 同品質、同任務成功條件記錄 wall time、GPU time、峰值 VRAM/RAM、資產大小、重試/人工、API 費用及可測電能；若 G/P 降低成本需計入建構與失敗 |

所有門檻為研究設計提案，不是現有模型能力。結構量測須能觀察最終生成輸出，不能只用自家 G-buffer 證明輸出沒漂移。沒有可靠 GT 的案例應標記量測限制。對盲評先預註冊假設、抽樣、評估順序及樣本量；若未達品質門檻，不能用成本節省宣稱同等效果。

### 11.5 最小交付物及判定

交付：可重現場景、生成前/後資產、相機設定、原始輸出、多組比較、逐例 failure log、成本原始紀錄、環境 manifest、簡單腳本與研究結論。無需 UI、通用 ECS、資料庫、分散式排程或代理社會。先有實驗再擴大 schema。

- Go：P 或另一候選在實際生成外觀下通過基本控制/持久性，品質有可接受證據；進入 GSC 實驗及後續動態切片。
- Pivot：幾何一致但 CG 感嚴重 → 針對材質/光照/幾何做消融，嘗試 G 或受限 T；品質足但結構漂移 → 將生成輸出回投影並驗證/拒絕，不直接擴建世界。
- No-go（對本假設）：在預先核准的模型、資源及修正預算內無法兼顧最低品質和一致性，或重用優勢不足。保存失敗並重新審查研究軸，不能以不斷更換模型掩蓋無結果。單一模型失敗不證明全部架構不可能。

## 12. GEN-002：GSC 核心實驗規格

在可用的生成外觀管線上，挑選表面有隱藏區域的資產；建立 A/B/C 視角、未觀測 D 區域與可觸發因果的區域。使用同一初始 revision 比較 Eager、Independent、Progressive 與 GSC，至少測 A→B→A、B→A→B、A/B 同時、重啟、觀測取消、模型升版、顯式編輯、重拓撲及分支回溯。Eager 與 Progressive 不得被故意限制成低品質基準。

| 假設 | 可證偽條件及測試 |
|---|---|
| H2a：已承諾狀態不漂移 | 同 revision 重訪/重啟 hash 不變，重疊區合法映射；任何未授權改寫即 FAIL |
| H2b：順序獨立或歷史一致 | Policy O 比較 AB/BA 在共同區域的資產/外觀差異及可見接縫；Policy H 比較同分支重播與重訪；若 O 未達標，明確降級 H，不宣稱 O 成功 |
| H2c：因果安全 | 離屏碰撞、視覺代理需辨識標記、未知區域與已知歷史衝突；對照全量模擬，已設定關鍵事件不得漏失；有限測試不證明全世界安全 |
| H2d：預算收益 | 代表性部分曝光/反覆觀測工作負載下，同品質總成本初步目標降低 ≥20%（相對強 Progressive/Eager 中適用者，含排程、儲存、重試）；同時測全曝光及 adversarial view sequence，找出退化區間 |
| H2e：非目標保存 | 新 region 生成不擅自修改既有幾何/物理；反射、陰影等合理畫面變動不得被誤判成狀態漂移 |

消融：有/無共享 surface state；有/無衝突仲裁；有/無順序規範化；有/無因果喚醒；有/無預算排程。測 coverage vs cost 曲線、品質/時間/儲存 Pareto、首次觀測 p50/p95、重訪成本、衝突率與已承諾錯誤的修復代價。若需要全部觀測時不比 eager 省，並非自動失敗；須證明目標工作負載有明確優勢且退化可控。若僅有工程整合價值，不強行聲稱論文或專利創新。

## 13. 技術選型與替換策略

| 層 | 第一輪建議 | 替代與選擇依據 |
|---|---|---|
| Orchestration | Python 3.10+，小型 typed contracts/CLI | profiling 後才 C++17/20；不要自製通用引擎 |
| Scene/Asset | OpenUSD 候選；先驗證 export/import、材質與相機往返 | 原生 Blender 場景 + manifest、glTF 等作最小比較；若 USD 阻塞首輪，保留接口後延，不硬導入 |
| PBR/render | Blender/Cycles 或 Eevee，依硬體與品質 | Unreal、其他 renderer；比較品質/成本/輸出通道/授權 |
| Physics | 初期已有引擎功能；動態切片選 MuJoCo 或其他適合後端 | Blender 物理、PhysX、其他；以 checkpoint、接觸、效能、互通選擇，不混用多個權威 solver |
| 生成幾何 | 現有合法 mesh 為控制；後續測 TRELLIS/Hunyuan3D 等候選 | 程序式、重建、其他模型；型號/版本/授權/VRAM 須重新核對 |
| 生成材質 | 支援 UV/世界空間輸出的可用模型或 depth-guided 回投影方法 | Text2Tex/TexFusion 類、其他 PBR 生成；必須驗證光照分離及授權 |
| Neural | 3DGS/Neural Shader 或受約束 transfer，按實驗決定 | 不同 neural field/多視角影片模型、蒸餾；不可預設兼容任意動態 |
| Journal / State | 版本化 manifest + 小型事件紀錄 + immutable blobs | 只有瓶頸出現才用 DB/分散式；不自寫大型交易平台 |
| Agent | 規則/輕量 policy 為 baseline，按需共享 LLM | batch、蒸餾、局部記憶；先驗證語意-物理閉環 |

在 GEN-000 確認 OS、GPU 型號/VRAM、CUDA/driver、RAM、磁碟、外部 API/網路、資產/模型使用授權、預算及時間。未知硬體不能承諾具體模型可執行。若無可用 GPU，CPU 渲染可校準控制組；可用遠端合法生成或預先生成資產，但若沒有可執行的真實生成路徑，只能標為部分 POC，不算完整驗證。選型依實測與授權，不按模型排行榜或廠牌決定。

## 14. 原生主線研發路線與階段閘門（取代 v0.3 路線）

此順序基於技術依賴及風險，**不是按早期開發便利性選擇最終模型**。世界狀態、GSC 與專家聯合學習從 T0 開始共同設計；基準工具不永久綁定產品。

| Gate | 工作 | 通過條件 |
|---|---|---|
| GEN-000 / T0 | 終局設計、教師與授權、資料工廠、硬體、對照組、預註冊指標 | 發起人核准具體實驗計畫 |
| GEN-001 / T1 | 教師 A 強基準、§11 垂直切片及學生 planner/geometry/appearance 相關特化 | 世界契約可驗證，實測教師與學生差距，選品質最佳路徑 |
| GEN-002 / T2 | 原生共享表示、GSC、跨視角、材質/光照解耦與順序實驗 | §12 及 §15 指標；共享與獨立消融 |
| GEN-003 / T2–T3 | 動態物理與 VPA、motion expert、內建 commit/solver、時間回溯 | 物理與動態外觀一致性；長 rollout 及精確基準 |
| GEN-004 / T3 | 影片與動態人物、joint training、時間與視覺專家對齊 | 等畫質/等任務與強影片基準盲測 |
| GEN-005 / T3 | 自主物件、獨立記憶、語意物理閉環 | 代理仲裁、因果安全與長期穩定 |
| GEN-006 / T4 | 剪枝、少步蒸餾、條件運算、資源循環、cache | 資源收益與畫質/控制不退化門檻 |
| GEN-007 / T5 | 完整原生 bundle/runtime、終局比較 | 無外部教師依賴；品質、控制、成本與回歸門檻 |

每個 gate 可回退或依賴關係交錯；不得以通過小場景代表終局能力。高品質模型保留容量與高品質模式，壓縮只在實證後採用。

## 15. 最終架構選型與原生模型實作規格（v0.4 新增，具優先權）

### 15.1 選型裁決：以終局能力而非初期便利性評估

發起人接受兩種方案，要求以高價值、高效果、最終成果選擇，而非 MVP 成本。為避免名稱混淆，本版 A/B/C 表示終局模型選型；§5 的 Path P/G/T 仍代表渲染路徑，§11 的實驗對照組標記另依該節定義。

| 評估維度 | A：獨立模型整合 | B：原生統一專家模型 | C：高度共享的單體端到端 |
|---|---|---|---|
| 視覺品質上限 | 高；可替換最強教師 | 高；取決於外觀專家容量與資料 | 高；但多任務干擾待驗證 |
| 物理與精準控制 | 高；外部硬約束 | 高；內建硬約束、可審核狀態 | 不保證；純 latent 難以硬鎖定 |
| 跨任務資訊重用 | 中；需跨模型介接 | 高；共享狀態與表徵 | 高；但過度共享可能負遷移 |
| 效率上限 | 中至高；依個別模型最佳化 | 高；特化、條件執行、共享編碼與快取 | 不確定；可能不必要地啟動大量參數 |
| 專家獨立擴展 | 高 | 高；接口穩定時可替換 | 較低 |
| 聯合學習與原生世界演化 | 中 | 高 | 高但可控性風險大 |
| 研發風險 | 高 | 極高 | 極高 |

**PROPOSED：選 B 為最終產品及論文主線，A 為教師工廠、強基準與可逆的備援；C 僅保留為消融與長期研究。** 原因並非 B 易於實作，而是有機會兼得高品質專家、可編輯狀態與條件運算。若 B 無法達到 A 的品質/成本門檻，允許擴大專家、減少共享、保留精確數值核心；不因追求單體模型而犧牲成果。表中判斷均為架構假設，沒有實測排名。

「單一模型」的嚴格定義：一個版本化 GENESIS checkpoint bundle（可分片）、共同 tokenizer/狀態契約、內部 forward/runtime、端到端可訓練的必要接口、統一輸入與輸出。不要求所有層共享權重、不要求單一檔案、不要求每一步可微，也不要求所有硬約束由神經網路學出。正式部署不得必須調用外部 LLM、外部 Diffusion 服務、Blender 或 Unreal；內建數值求解器、幾何投影及 GPU kernel 合法。一般 PyTorch/CUDA 等執行依賴並不等於外部生成模型。若部分能力仍依賴外部教師，標為 hybrid baseline，不得標為完成原生化。

### 15.2 目標計算圖與責任邊界

```text
Text / Reference / Video / Control / Sensor
    │
    ├─ Text encoder ─┐
    ├─ Vision encoder ├── Shared semantic/object context ── Task/compute router
    └─ Control encoder┘                 │                      │
                                        ▼                      ▼
                             Persistent typed world state ←→ Expert modules
                               │          │                   ├ Planner / Edit
                               │          │                   ├ Geometry / Refine
                               │          │                   ├ Appearance / Material
                               │          │                   ├ Motion / Agent Policy
                               │          │                   └ Learned Dynamics
                               │          ▼
                               │   Native Constraint/Commit Core
                               │   collision, locks, events, snapshots, budget
                               │          │
                               └──────────┴─ Camera/light/observation request
                                             │
                                    Visibility / GSC / LOD scheduler
                                             │
                                    World-space appearance cache
                                             │
                               Native differentiable/physical renderer
                                             │
                               Optional distilled residual/temporal renderer
                                             │
                                   RGB / Video / Depth / ID / State
```

推薦以 task-directed Mixture-of-Transformers / modular experts 為外部設計概念，而非一開始硬套某個標準 MoE layer。控制流先用明確任務路由，模型學習是否需加密推理、局部精修、選專家與品質預算；後續再比較 learned routing。每個專家可有不同演算法、維度與時間頻率。共享的主要是物件/關係語意、世界狀態查詢及部分 encoder；幾何稀疏結構、連續物理張量、PBR maps、局部高維 latent 保持各自適當的表示，不能把全部物理與像素硬塞入單一文字 token。稀疏注意力、空間索引與局部交互避免全物件 O(N²) 注意力；渲染可 batch，動態狀態與 cache keys 必須隔離不同世界/分支。

| 專家 | 輸入→輸出 | 推薦學生形式及界線 |
|---|---|---|
| Planner/Edit | 多模態需求＋物件上下文→typed scene plan、patch、驗證條件 | 預訓練小型語言/多模態 backbone 特化；受 schema 約束解碼；無任意工具程式執行 |
| Geometry | 物件條件、多視角＋粗幾何→mesh/SDF/sparse latent、局部殘差 | 3D transformer/flow；粗到細 recurrent refinement；鎖住已承諾區域，獨立碰撞代理 |
| Appearance | 幾何、UV/位置、語意、材質需求→PBR 或 world-space neural appearance | conditional flow/diffusion；生成/補全後承諾；分離光照，避免將陰影烘入 albedo |
| Motion/Agent | 骨架、目標、感知、記憶→動作/意圖/力矩候選 | 時序 transformer、policy；不直接覆寫權威物理 |
| Dynamics | 狀態、接觸、action→加速度/狀態殘差及不確定性 | graph/時序 surrogate；精確求解器作高風險 fallback；守恆/接觸約束內建 |
| Renderer | 持久狀態、相機、光照、G-buffer、時間條件→RGB/影片 | 優先原生 raster/光追/神經著色；選擇性 few-step residual diffusion/flow，不得改寫世界 ID 或因果 |
| Validation | 候選 patch/觀測、已承諾條件→誤差與允許/拒絕 | 獨立 GT/解析式檢查優先，學習式檢查為輔；不讓生成器自己成為唯一裁判 |

GSC 在 observation request 或 causal request 時觸發生成，輸出先驗證後原子提交；失敗有限重試、降級或顯式 unresolved。Geometry refinement 每輪比較誤差、保留鎖定區、限制最大輪數及成本，達標即停止；不得永無止境地去噪。材質、光照、相機與物理狀態獨立，修改時保留不相關欄位與歷史分支。任意幀編輯須遵守 §7 的因果語意。

### 15.3 多教師蒸餾：不是權重拼接

教師權重與任務/latent/tokenizer 通常不同。訓練方式依可取得的訊號分級：有合法開放權重時使用 logit/feature/velocity/latent distillation（不同維度以 projector 對齊）；只有合法黑箱輸出時使用可驗證的 response distillation / synthetic supervised learning，不能假裝取得 logits 或原始權重。閉源 GPT、Seedance 等不是硬依賴；API、輸出訓練、競品蒸餾與資料授權必須逐項核對，不可繞過限制。教師品質不是 GT；真實資料、解析物理與人工審核共同校準。

| 教師來源 | 蒸餾訊號 | 不強制繼承的能力 |
|---|---|---|
| 開放多模態 LLM（Qwen 等候選） | 場景圖、合法 typed edit、規劃候選、結果評分、修正序列；可取得時 logits | 通用長文、無關任務能力；保留必要語意常識與輸入理解 |
| 3D 生成教師（TRELLIS/Hunyuan3D 等候選） | 多視角一致幾何、mesh/SDF、occupancy、normal、局部 refinement pairs | 與目標資料契約無關的輸出頭 |
| 圖像/材質 diffusion 或 flow | world-space 紋理/材質條件、teacher noise/velocity、對應多視角輸出 | 無約束重新決定物件位置、相機及場景結構 |
| 影片/transfer 教師 | 具同步相機、depth/ID/normal/motion 條件的 clips、時間一致 residual | 每幀從零重新生成世界；與渲染無關的運動規劃 |
| Blender/MuJoCo/其他經核准 solver | 精確或高可信相機、PBR、碰撞、姿態、action、checkpoint、反事實 rollout | 不在目標物理域內的昂貴功能；不刪除硬約束 |
| 真實多視角/影片＋視覺教師 | 真實感、重投影、估計姿態/深度、身分、材質、動作 | 偽標籤不可視為已確認物理真值 |

教師資料生成可以使用 A 的最佳模型組合與成熟工具；不限制終局 B 的內部形式。多教師互相矛盾時以 GT/明確使用者控制優先，再按任務與可信度加權；不盲目平均教師輸出。建立教師集成品質上限與單教師對照，記錄 student/teacher 差距。

### 15.4 訓練資料契約與採集方法

每筆樣本為 versioned world episode：episode_id、asset IDs、canonical units/axes、相機內外參、光源、時間戳、初始世界、後續狀態、intent/action、events、RGB/depth/normal/instance/material/motion vectors（可用時）、visibility mask、鎖定區域、來源/授權/教師版本/seed、品質與置信度。不可用的欄位加 mask，不把缺失當成零。使用同一世界生成多相機、重打光、編輯前後、遮擋/重新觀測、反事實動作及分支 pairs。保留未承諾區域與兩種觀測順序，訓練 GSC。

資料構成：合法真實圖片/影片、多視角掃描及動捕、合法 3D 資產（如 Objaverse、ABO 等候選，逐資產確認授權）、模擬器 GT、教師合成輸出、人工審核難例。真實影像通常不含完整 PBR/碰撞/因果狀態，不能只蒸餾影片像素就期待學到權威世界。以 scene/asset family/identity 分組切分 train/validation/test，防止同模型生成的相似樣本洩漏；獨立真實測試集測 domain gap。用 hard-negative pairs（錯 ID、穿模、錯反射、錯光照、非目標改動）、teacher uncertainty、品質過濾、資料 lineage 及去重。樣本數依 learning curve 決定，先估算 bytes/episode、teacher GPU-hours 與授權成本，再按物件類別與任務覆蓋分配，而非虛構足夠的資料量。

### 15.5 訓練策略：先專業化、再對齊、再聯合最佳化（不是產品降級）

1. T0：建立共同世界 schema、教師與資料工廠；在相同測試集量測 A 強基準。各專家選相容合法預訓練初始化，非全模型從零開始。
2. T1：各學生專家以對應任務監督與 KD 獨立特化。保留容量較大的生成專家直到品質達標；凍結不相關部分，減少多任務互擾。
3. T2：世界表示、latent projector、跨專家 cross-attention 與 typed patch 對齊；先以 teacher-forced 世界狀態，再用 student rollout 暴露誤差，加入跨視角/跨任務一致性。
4. T3：聯合訓練與閉環 fine-tuning。先凍結高品質 renderer 作穩定基準，再按驗證結果分組解凍；對長時程 rollout、局部編輯、GSC 與 multi-agent 分別評估。使用 task-balanced sampling、梯度尺度與 cosine 衝突監控，必要時比較 PCGrad、分支或減少共享；不得以總 loss 下降掩蓋某專家退化。
5. T4：壓縮、蒸餾生成步數、路由與排程最佳化；逐項消融並重新校準。保持最高品質模式，另建平衡/即時模式；不因縮減模型尺寸而犧牲畫質或硬約束。
6. T5：原生 runtime 整合與部署，不依賴外部教師；在保留集做與 A、直接影片生成及精確 solver 的品質、控制、成本、魯棒性比較。

Loss 示例（按任務/可用標籤 mask，並非全部樣本都具備）：L = Σ λ_k L_task,k + λ_KD L_KD + λ_cross L_crossview + λ_temp L_rollout + λ_lock L_preserve + λ_cost L_compute。幾何用 surface/normal/depth/occupancy；材質用 GT maps 與 relighting；視覺用 perceptual/分布與人評；物理用狀態/接觸/守恆誤差；控制用目標與非目標變更；GSC 用順序、承諾穩定及重用成本。硬性 schema、鎖定欄位、碰撞/資源安全由求解器、投影、驗證及提交權約束，不能只靠 loss。對不可微模組使用 supervised targets、離線資料或有界策略最佳化，不能宣稱整個 runtime 可微。

### 15.6 如何真正移除 Diffusion／LLM 的冗餘

**能力裁剪優先於盲目層裁剪。** 建議四個獨立旋鈕：

- 功能：從任務定義切掉無約束 text-to-video 的責任；讓外觀專家僅生成受世界狀態約束的紋理、材質、動態 residual。不是證明原教師中存在可單獨刪除的「場景理解層」。
- 結構：對已完成專業化的學生做 attention head/FFN channel/layer/專家剪枝，依敏感度與 kernel 支援選擇，恢復訓練；比較共享 encoder 與獨立 encoder 的畫質/效率。可訓練 smaller student 不一定要先剪大模型。
- 生成：使用 consistency/distillation、DMD 類方法或 flow 蒸餾，測試少步與高品質模式（例如 1/2/4/8 steps 與原步數對照）；先減少每幀神經重繪，再縮減必要的生成步數。不可假定單步永遠保留細節與多樣性。
- 執行：FP16/BF16、INT8 或其他量化按專家敏感度驗證；稀疏路由、batch、cache、world-space 重用、非因果細節延遲生成。MoE 降低 active FLOPs 不等於降低總權重記憶體；路由、傳輸與 KV/cache 也要計費。壓縮前後比較峰值 VRAM、GPU seconds、每瓦吞吐、P95、品質與失敗率，不以參數量判勝負。

推薦先確保教師級外觀能力與控制正確，再按 Pareto frontier 選壓縮程度。若高品質渲染需較大專家，保留它並降低其喚醒頻率；不預先要求所有專家同尺寸。教師可以保留在離線資料工廠，但正式推理 bundle 不需它們。

### 15.7 實作條件、計算資源與部署

建議 PyTorch/BF16、GPU 可微渲染/原生 CUDA 或其他支援後端、Python 3.10+ typed contracts、C++17/20 內建狀態/物理/渲染熱點（依 profiler），checkpoint sharding、FSDP/ZeRO 或同級方案、activation checkpointing、混合精度、梯度累積、資料版本化。版本需依實際 GPU/driver 驗證；不得把任一庫視為永久必要。高吞吐需本地 NVMe cache、足夠 CPU/RAM、資料管線及高速 GPU 互連。可分專家訓練並交替載入，聯合訓練時再分片；保留 optimizer/checkpoint/RNG/版本以重啟。

規劃估算（非最低規格或承諾）：BF16 權重 2 bytes/parameter；常見 mixed precision AdamW 訓練約 12–18 bytes/parameter（視 master weights、梯度/optimizer dtype、分片而異），不含 activation、渲染、教師、通訊 buffer。1B 約 2 GB 權重、12–18 GB 靜態訓練狀態；7B 約 14 GB、84–126 GB；30B 約 60 GB、360–540 GB。實際還要加峰值 activation、長影片 latent、geometry、KV cache 等；不可將單純權重估算當 VRAM 需求。示例資源級別：單張 24–48 GB 適合教師離線產生/部分學生微調與小專家；4–8 張 80 GB 級 GPU 可作多專家聯合研究候選；高解析長時序大規模教師級生成可能需要更大集群。上述均須以實測 memory profile 和 throughput 決定，非效果保證或購買建議。沒有 hardware/budget 資料，不能斷言哪個參數量可達 Seedance 級效果。

實際成本公式：C_total = teacher generation + data processing/storage + expert training + joint training + compression/validation + repeated failed experiments + deployment/inference。訓練 GPU-hours = Σ GPU_count × wall-hours；按硬體實測 throughput、資料量、epochs 或 token/latent 數估算。推理與訓練分別計算 GPU-hours、電耗、費用；若訓練成本要攤銷至 N 次成功交付，加入 C_train/N。不同解析度/幀率/時長必須在相同品質門檻比較。不要將 MoE 總參數當 active compute，也不要將學生節省成本等同於抵銷實際電耗。

### 15.8 終局驗收、架構競賽與失敗判定

採 A（最佳合法教師管線）、B（原生共享＋特化）、C（高共享單體，資源允許才做）、direct video、B-no-GSC、B-no-sharing、B-uncompressed 等對照。在相同訓練/推理預算或明確分開報告 Pareto frontier。固定測試集、解析度/時長/硬體、seed 族與編輯任務、盲評；報告平均及尾部/置信區間。禁止只挑漂亮片段。

| 終局門檻（草案，須預註冊） | 指標 |
|---|---|
| 視覺品質不得明顯劣於強基準 | 人類盲評偏好/等效界線；感知與時間品質指標輔助，不能只用一種分數 |
| 精準與持久性優於直接生成 | ID/姿態、幾何重投影、非目標狀態 hash/遮罩差異、跨視角/長片漂移、可控任務成功率 |
| 物理與因果 | 碰撞/穿透、狀態 rollout 誤差、離屏事件、修改後 replay、無非法狀態提交 |
| 效率 | 在等品質/等成功率下 GPU-seconds、VRAM、耗電、P95 latency、重試及總成功交付成本 |
| 原生性 | 全流程離線由 bundle/runtime 完成，無外部教師服務與 3D 軟體必需依賴 |
| 可擴展性 | 新物件/新專家不破壞其他功能；共享比獨立的收益以消融證明 |

若 B 在品質或控制失敗，先定位共享干擾、容量不足、教師資料品質、world-space 表示瓶頸；擴大專家或降低共享，而非調低品質目標。如果無法達到教師的真實感，不宣稱取代頂級影片模型；若相同品質下 B 沒有成本優勢，明確記錄，仍可評估控制、可編輯性價值。對 GSC 無顯著節省或引入漂移時保留 eager generation 模式。所有門檻按真實硬體與基準核准，不能事後移動門柱。

### 15.9 新增開放研究議題

OPEN-N01：共享 world latent 是否應跨所有任務，還是只共享語意與狀態查詢？量測負遷移、重用率、品質。OPEN-N02：如何把世界空間神經材質與高品質動態人臉/頭髮結合而不重繪幾何？OPEN-N03：教師輸出蒸餾與開權重 feature distillation 的品質差距；是否需要共同訓練生成教師。OPEN-N04：動態路由如何感知因果風險、未觀測區與品質預算；比較固定路由。OPEN-N05：蒸餾與剪枝是否應按專家做異質容量配置；比較 quality frontier 而非固定參數數目。OPEN-N06：3D 物理 token 與時間 latent 如何學到可干預而非僅相關的轉移；用反事實 pairs。OPEN-N07：可微渲染與解析約束、native solvers 的梯度橋接。OPEN-N08：以學生 rollout 產生訓練資料是否造成 feedback collapse；外部真實資料/教師校準、版本回滾。OPEN-N09：學習式排程能否在因果完整性下減少推理，與傳統 LOD 對照。OPEN-N10：世界/專家權重是否可跨裝置分布，如何驗證事件一致性與通訊成本。OPEN-N11：可逆/量子運算只在有明確可驗證加速子問題時研究。

### 15.10 研究依據與界線

- [Mod-Squad (2022)](https://arxiv.org/abs/2212.08066)：模組化多任務專家，支持共享與專精平衡的研究方向。
- [m2mKD (2024)](https://arxiv.org/abs/2402.16918)：模組至模組蒸餾案例，不證明跨異質模型任意權重可融合。
- [Deep multi-task learning review](https://link.springer.com/article/10.1007/s41060-025-00892-y)：過度共享與負遷移、條件式架構的取捨。
- [Neural Modular World Model](https://people.csail.mit.edu/frankzydou/files/Neural_Modular_World_Model.pdf)：幾何/材質/外觀/光照等可互通模組的世界模型研究方向。
- [NVIDIA Cosmos distillation](https://research.nvidia.com/labs/cosmos-lab/blog/cosmos-simulation-distillation/)：少步生成與串流模擬蒸餾的技術案例，不能直接外推至 GENESIS 的完整模型。
- [NVIDIA Cosmos framework](https://developer.nvidia.com/blog/build-world-models-for-interactive-simulation-with-nvidia-cosmos)：模組化訓練、蒸餾與量化工具方向。

本輪採公開摘要或官方技術頁的有限結論，沒有重現結果、完整論文審查、權重下載、訓練、benchmark 或原創性檢索。教師實際可取得性、license、訓練條款、效能與成本需 GEN-000 核實。不得將上述研究描述為已證明 GENESIS 全部能力可達成。

## 16. 優缺點與風險登錄

預期優點：穩定 ID 與資產重用、明確可編輯世界、跨鏡頭及長片控制、分支回溯、硬約束與視覺美學分離、自主物件及計算效率研究。預期缺點：建構與整合成本、混合表示對齊、未知背面/材質不可識別、超擬真瓶頸、世界狀態膨脹、長期互動與因果計算困難、抽象創作不一定適合物理世界。這些都是研究預測，非已測成果。

| ID | 優先 | 風險／反例 | 改進與觸發行動 |
|---|---|---|---|
| R01 | P0 | 自製引擎耗盡研究資源 | 先成熟後端；沒有實驗需求不新建通用核心 |
| R02 | P0 | PBR 外觀低於直接生成畫質 | 盲評與材質/幾何/光照消融；試 G/T；預算內仍不合格即 pivot |
| R03 | P0 | T 路徑結構幻覺/閃爍 | 外部輸出驗證，世界空間回投影、限制修改或拒絕 |
| R04 | P0 | 3DGS 不能直接重打光/動畫/碰撞 | mesh proxy、材質分解、物件座標、獨立 relighting/deformation 測試 |
| R05 | P0 | USD composition 被誤當 transaction 或 solver | revision manifest、runtime state、單寫者及 crash recovery；USD adapter 測試 |
| R06 | P0 | 單張圖推斷幾何/材質非唯一 | 多視角/尺度/約束、保存未知；不可聲稱真實重建 |
| R07 | P0 | 首次承諾錯誤、接縫、順序偏差 | Policy O/H、聯合視角、coverage、合法新 revision 精修 |
| R08 | P0 | 離屏事件或代理感知被延遲忽略 | 因果優先、保守喚醒、全量對照、回退；測試反例 |
| R09 | P0 | 成本優勢被重型每次推理抵銷 | P/G/T 分開量測，計入重試和人工；無交叉點時調整定位 |
| R10 | P0 | 原創性不足，已有逐視角生成 | 正式 related work/專利檢索，強 Progressive 對照，僅主張實測增益 |
| R11 | P1 | 動態人臉、皮膚、毛髮、衣物、透明/流體極難 | 分類擴充，先剛體與單一角色，非關鍵細節近似 |
| R12 | P1 | 修改後因果連鎖與跨平台 replay 不一致 | 完整 integration checkpoint、事件/RNG、全量 rollout、容差 |
| R13 | P1 | 多模組座標、單位、時間及色彩不對齊 | schema/轉換 invariant、往返測試、可見標記校準 |
| R14 | P1 | 快照/外觀 asset 儲存膨脹 | 內容定址、增量引用、壓縮與安全 GC、可重播保留政策 |
| R15 | P1 | 中控排程及多代理推理瓶頸 | 先 profiling、共享 policy/batch、deadline、必要時分區 |
| R16 | P1 | 代理非法意圖、工具濫用、資源失控 | typed intents、sandbox、least privilege、budget、timeout/cancel |
| R17 | P1 | 自生成資料反覆學習錯誤 | 外部真值/物理檢查、資料 lineage、回滾 |
| R18 | P0 | 模型/資產授權、人物隱私、外部 API 成本 | 審查研究/商用權利、記錄來源、不得擅自上傳或花費 |
| R19 | P0 | 比較不公平、黑盒模型成本不可見 | 同任務、原生控制、品質門檻、全部失敗、盲測；未知 N/A |
| R20 | P2 | 統一模型追求犧牲硬控制 | 混合基準、同契約驗收、逐模組神經化 |
| R21 | P0 | 世界狀態正確但畫面說謊 | 最終畫面獨立驗證，不用內部 G-buffer 自證；標記失敗輸出 |
| R22 | P1 | 對應 region key 因重拓撲/變形失效 | 映射/遷移測試、版本化；無法映射則新分支 |
| R23 | P1 | 多視角同時承諾造成競爭、崩潰半提交 | 原子 manifest、staging、base revision 檢查、cancel/retry 與 recovery 測試 |

必測工程邊界：無效/重複 ID、空場景、NaN/Inf、負質量、非法姿態/尺度、資產缺失、schema 不相容、超時/OOM、取消、衝突/過期 patch、tick 倒退、極速穿透、休眠物件受到外力、遮擋/反射、快取失效、模型升版、分支隔離、快照損毀、資源配額耗盡。不可用看似合理的圖像掩蓋失敗。

## 17. 開放研究池：保留持續發想、調整及推翻的空間

本章不是全部必做的 backlog。每次選取一個主要假設，說明與既有技術差異、最小對照實驗、可接受/停止條件，再決定保留、替換或擱置。

| ID / 優先 | 開放問題 | GPT v0.3 明確初始觀點與驗證方向 |
|---|---|---|
| Q01/P0 | 是否必須儲存完整 3D？ | 不必。先 mesh/碰撞/外觀/未展開區域分離；比較單一與多重表示的誤差與成本。 |
| Q02/P0 | 已生成細節如何不再抽卡？ | 保存實際產物與版本，而非僅 seed；GSC 承諾測重啟、重訪及模型升版。 |
| Q03/P0 | 如何兼顧擬真與結構？ | 世界空間 P 路徑先驗證、T 為對照，G 競爭；不預定唯一贏家。 |
| Q04/P0 | 未觀測區域如何保持因果？ | 不可把未入鏡當無因果；保守界限與全量基準，依因果需要具體化。 |
| Q05/P0 | 何時比直接影片生成便宜？ | 品質門檻下測每種工作流成本曲線與重用率，不設定通用次數。 |
| Q06/P0 | 觀測順序是否可決定結果？ | O 優先研究，H 為明確 fallback；避免將兩種語意混報。 |
| Q07/P1 | 能否局部重播？ | 先 full rollout；若熱點顯著才研究保守依賴界限與局部重播。 |
| Q08/P1 | 多物件自主性如何擴展？ | 分級 policy、共享權重、batch；大型 LLM 僅處理高價值決策。 |
| Q09/P1 | 資訊回饋能否降算力？ | 有條件快取與蒸餾，計入驗證、儲存及失效；用重訪工作負載比較。 |
| Q10/P1 | 能否硬定義風格？ | 鎖定可量化參數，藝術語意為軟約束；用跨光照/鏡頭一致性驗證。 |
| Q11/P2 | 虛擬生態是否可自主演化？ | 簡化生長、資源與競爭規則，先測穩定性、資源上限與自主演化多樣性。 |
| Q12/P2 | 能否共享 latent/統一訓練？ | 可以研究，不預設比模組化強；先以神經材質、detail policy 或 learned physics 做替換實驗。 |
| Q13/P2 | 量子/可逆/神經形態運算？ | 只在具體子問題、可測加速、實體成本可比時納入；非能量自給方案。 |
| Q14/P2 | 非物理/抽象創作如何支援？ | 自訂世界規則或 T/直接生成分支；明確區分真實物理與藝術模式。 |
| Q15/P2 | 分散式世界是否必要？ | 先測單寫者瓶頸；跨區事件、時間、故障恢復與一致性需先定義。 |
| Q16/P1 | 同一世界是否只能有同一畫面？ | 不。同一 revision 可有不同鏡頭/風格；鎖定的是身分與世界承諾，不是所有像素。 |
| Q17/P0 | 如何與既有 Progressive 生成區別？ | 加入承諾、順序、並行、因果與預算的聯合實驗；不能只勝過弱基準。 |
| Q18/P1 | 外觀和物理如何共同學習？ | VPA 以 mesh/collision/rig/affordance 映射為基準；測生成資產碰撞及操作成功率。 |
| Q19/P1 | GSC 是否會讓先生成的錯誤永久化？ | 支援顯式精修與修訂分支，對已承諾區域有版本約束；比較接縫修復成本。 |
| Q20/P1 | 觀測者可否不一致地看到不同細節？ | 區分視角依賴光學與世界狀態；同 revision 的物件本體不能任意漂移，藝術模式另定。 |
| Q21/P1 | 如何自動選 P/G/T？ | 依品質風險、資產類型、重用率與 budget 路由；先記錄人工決策，再學習 policy。 |
| Q22/P2 | 能否用視覺觀測主動發現世界矛盾？ | Validator 產生結構化修正建議，禁止直接覆寫已提交狀態；比較真實錯誤率及誤拒率。 |
| Q23/P2 | 可否用跨觀測共享 latent 取代大量貼圖？ | 以可隨機存取、版本可追溯、局部編輯及重現成本為指標；與實體資產 cache 比較。 |
| Q24/P2 | 世界能否隨時間自主提升模型能力？ | 受控離線訓練、外部驗證、模型版本切換；不讓運行中代理自行無限制改寫權重。 |

新想法模板（保留已否決想法及原因）：

```markdown
### IDEA-XXX — 標題
- 日期／提出者／來源：
- 問題與現有基準：
- 可證偽假設（X 導致 Y，原因 Z）：
- 與既有研究/本版差異：
- 替代方案（含維持現狀）：
- 影響模組、資料契約與依賴：
- 最小實驗、對照、消融：
- 成功/停止條件與最壞反例：
- 成本、授權、安全與回滾：
- 狀態：Proposed / Approved / Testing / Accepted / Rejected / Deferred
- 結果、原始紀錄及決策：未驗證則留空
```

## 18. 工程規範與 AI Agent 交接

只建當前實驗必要的目錄。建議初始結構（非已存在）：

```text
Agent.md (或依工具慣例命名 AGENTS.md)
README.md
experiments/gen_001/{config, scripts, fixtures, results_manifest}
src/genesis/{contracts, coordinator, adapters, validation}
tests/{unit,integration}
docs/{decisions,research,handoffs}
```

大型模型、資產與影片不直接放 Git；保存來源、授權、版本/hash、取得指令及 manifest。需要 GSC、agents、scheduler、native/C++ 時才新增模組。遵循 SRP、DRY、SOLID、Dependency Inversion；Domain 不直接依賴 Blender、USD、模型 SDK。Python 3.10+ 使用 type hints、Protocol、輸入驗證、guard clauses、明確例外；C++17/20 使用 headers、RAII、明確所有權及執行緒安全。註解說明 Why，不重述語法。限制任務範圍、重試、資源、外部工具權限；不執行模型任意輸出的程式；不得提交憑證或私人資料。

### 18.1 強制工作流程

1. 讀取本文件與實際 repo、git status、依賴、環境、最近實驗、ADR 及 handoff。以實際證據為準；沒有證據的項目標 UNKNOWN。歷史 v0.1 的 CPU-first 與 v0.2 的絕對一致性說法不再作為執行規範。
2. Phase A：深度審核與規劃。列出具體問題、Code Smells、安全/記憶體/並行風險、邊界、影響範圍、替代方案、資料契約、圖或資料流、測試/回滾、預算及接受條件。**停止並詢問「是否核准此計劃？」**
3. Phase B：核准後每次只實作一個功能組，依核准範圍進行。附測試/範例，記錄真實執行命令、PASS/FAIL/NOT RUN 及結果。每個迭代結束後**停止並詢問「是否繼續？」**。不得自動跨階段。
4. 可提出推翻本版的新研究想法；重大改動用簡短 ADR 記錄假設、選擇、替代、證據、影響與回滾。不為形式預先建立多份 ADR 或空模組。必須尊重發起人的原始願景，不因個別工具方便而永久鎖定架構。
5. 禁止假造 benchmark、文獻、模型能力、已下載權重、測試通過或實作狀態。未測的結論明確標記；不承諾背景工作。大型下載、付費 API、部署、外部傳輸及訓練前取得授權。所有交接採繁體中文，識別字使用語意化英文。

### 18.2 第一個待辦 GEN-000（不直接實作）

- 依 §15 選原生專家模型 B 主線，確認終局品質、控制、原生性與資源門檻；A 為強教師基準。提出共享與獨立專家兩種消融，保留 C 研究選項。
- 查實硬體/OS/VRAM/磁碟、資料/教師權重及 API 訓練授權；估算資料生成、GPU-hours、訓練及推理預算。無資訊標 UNKNOWN。
- 提出共同 world episode schema、模型專家尺寸候選與初始化、可取得教師訊號、T0–T1 訓練資料/切分/驗證、§11 垂直切片對照、失敗與回滾方案；不要僅做工具串接。
- 審查技術風險與邊界，提交計畫、測試矩陣與驗收條件，詢問「是否核准此計劃？」。未核准不得實作或大型下載。

### 18.3 每次迭代交接模板

```markdown
## Handoff YYYY-MM-DD — GEN-XXX
- 階段／核准範圍／執行環境：
- 完成事項、變更檔案、決策及原因：
- 實際命令、依賴/模型/資產版本與授權：
- 測試 PASS / FAIL / NOT RUN（原因）：
- Benchmark 原始資料、硬體、seed、樣本、失敗及不確定性：
- 已知缺陷、未確認假設與回滾：
- 新增／更新／否決的研究想法：
- 下一個最小工作與驗收條件：
- 下一步核准：No / Yes（範圍）
```

## 19. 文獻與技術依據（有限核查，不是完整 prior-art review）

以下為本版查閱的公開技術頁面或論文摘要/專案頁，並非已執行所有程式、完整重現論文或專利檢索。不得從作者展示外推本專案能力；下一階段針對相近研究進行正式比較。

| Ref | 來源 | 本版採用的有限結論 |
|---|---|---|
| R1 | [OpenUSD Introduction](https://openusd.org/release/intro.html) | Layer stacks、variants、value clips 等場景組合能力；支持場景表示候選，不證明交易/重播能力。 |
| R2 | [NVIDIA Learn OpenUSD — Layers](https://docs.nvidia.com/learn-openusd/latest/composition-basics/layers.html) | 分層組合及覆寫場景資料。 |
| R3 | [NVIDIA Learn OpenUSD — Variant Sets](https://docs.nvidia.com/learn-openusd/latest/creating-composition-arcs/variant-sets/what-are-variant-sets.html) | 變體可切換，結構變化可能重新組合；不能視為免費運算。 |
| R4 | [TEXTure (2023)](https://arxiv.org/abs/2302.01721) | 逐視角文字引導生成/編輯紋理已存在；多視角生成有一致性挑戰。 |
| R5 | [Text2Tex (ICCV 2023)](https://daveredrum.github.io/Text2Tex/) | 漸進式紋理生成與缺失區域補繪；直接限制「首次觀測生成」原創性主張。 |
| R6 | [TexFusion (2023)](https://research.nvidia.com/labs/toronto-ai/texfusion/) | 多視角去噪整合至共享 latent texture，為 GSC 的強相關基準。 |
| R7 | [3D Gaussian Splatting (2023)](https://arxiv.org/abs/2308.04079) | 高效率 radiance field 表示與渲染；不直接保證物理幾何、材質解耦或 relighting。 |
| R8 | [NVIDIA Cosmos-Transfer2.5](https://research.nvidia.com/labs/cosmos-lab/cosmos-transfer2.5/) | 多控制條件與多視角等生成能力；T 路徑是有價值的對照，而非已被證明無效。 |
| R9 | [MuJoCo Computation](https://mujoco.readthedocs.io/en/stable/computation.html) | 保存必要 integration state；精確重現有版本/架構條件。 |
| R10 | [WonderWorld: Interactive 3D Scene Generation](https://research.google/pubs/wonderworld-interactive-3d-scene-generation/) | 互動 3D 場景生成方向；進一步檢索場景增量生成與持久性。 |

v0.1 另列出 [Generative Agents](https://arxiv.org/abs/2304.03442)、[Learning to Simulate Complex Physics with Graph Networks](https://proceedings.mlr.press/v119/sanchez-gonzalez20a.html)、[TRELLIS.2](https://github.com/microsoft/TRELLIS.2)、[Genie 3](https://deepmind.google/blog/genie-3-a-new-frontier-for-world-models/) 等，保留作後續研究入口，本輪未全面重新核查其技術與授權。先前對話提及的其他近期模型、論文名稱、排名及效能數字若未可靠核實，不作架構前提或證據。

下一輪文獻查核優先：neural scene graphs、persistent world models、progressive multi-view texturing、procedural lazy generation、scene completion/outpainting、object-centric dynamic radiance fields、appearance decomposition、multi-agent causal simulation、transactional state、adaptive compute。正式研究需建立最接近方法的對照矩陣，記錄公開日期、方法差異、限制、資料與程式可得性；若涉及專利須獨立檢索，不因使用自訂名稱就宣稱新穎性。

## 20. 最終技術立場、待核准事項與修訂紀錄

本版推薦原生統一專家模型 B 作為終局產品，A 為教師工廠、強對照與備援，C 為消融研究。以品質、精準控制、一致性、可編輯性、原生部署及同品質成本共同評估；不以 MVP 易做與否選終局。GSC、VPA、因果約束與三種渲染路徑仍保留。§15 的架構、資料與訓練規格優先於較早的暫定設計。

待核准：硬體/預算、資產與模型訓練授權、教師/資料、學生容量及共享程度、品質/成本容差、原生 runtime 與求解器策略。所有設計未實測；無已完成模型、benchmark、專利或原創性證明。允許實驗推翻選型。

| 版本 | 日期 | 變更 |
|---|---|---|
| v0.1.0 | 2026-12-14 | GPT 初版：權威世界、幾何/材質/動作、CDLWM、自主物件、資源循環、CPU-first、原生模型遠期路線。 |
| v0.2.0 | 2026-12-14 | Neon 提供的跨模型評析（附件標為 Gemini）：批判重造引擎、screen-space、一般 LOD 創新性、成本假設與 MVP 順序。 |
| v0.3.0 | 2026-12-14 | GPT 二輪審查：成熟後端＋薄權威層、P/G/T 路徑、GSC 狀態機及 O/H 語意、強 baseline、Risk-First MVP、完整成本及失敗條件、開放研究池。 |
| v0.4.0 | 2026-12-14 | 終局原生統一專家模型優先、多教師蒸餾、共同世界資料、訓練/壓縮/runtime、硬體與品質門檻；調整路線。待核准。 |

**長期願景不變：不要為了生成一段影片重新創造整個世界；建立一個能被持續觀測、修改及演化的世界，讓影片成為它的輸出。短期策略可以被實驗推翻，長期願景不應被特定模型或工具綁定。**
