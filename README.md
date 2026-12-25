# GENESIS

**以自主認知為優先的生成式世界模型研究**

**Cognition-first research on generative world models**

[繁體中文](#zh) · [English](#en) · [Studio](docs/STUDIO.md) · [Roadmap](PROJECT_PLAN.md) · [Architecture](docs/ARCHITECTURE_LOCK.md) · [Branch map](docs/BRANCH_MAP.md) · [License](#license)

![GENESIS Studio — 原件與放大位移對照 / Original geometry and magnified displacement](docs/studio/wf3b-pull.png)

*Studio 研究畫面：生成件與合成拉伸試驗的位移對照，位移放大 5,000 倍並以顏色表示。此案例需要本機研究產物。*

*Studio research view: a generated part and its displacement under a synthetic tensile load, magnified 5,000× and color-coded. This example requires local research artifacts.*

<a id="zh"></a>

## 繁體中文

### 研究目標

GENESIS 的願景是建立一個能夠**持續存在、自主學習並演化的世界**。世界具有自己的狀態、物理規則、因果關係與歷史；其中的個體透過感知、記憶、預測、決策及行動累積經驗、維持身分並適應變化。文字、影像、三維模型及其他感測輸出，是對同一世界的不同觀測與呈現方式。

兩項終局目標並列，皆依 [MAB-1.1 需求與驗收依據](docs/REQUIREMENTS.md) 進行驗證：

| 里程碑 | 目標 |
|---|---|
| **M1 · 超擬真生成** | 建立可編輯的三維物件及一致的材質、光影和動態，在可比較的條件下達到或超越指定的高品質影像與影片生成基準（Seedance／MiniMax H3）。 |
| **M2 · 自主世界** | 建立不依賴攝影機持續運行的世界，讓個體的感知、記憶、情緒、目標、行動及溝通與多物件物理交互形成可驗證的閉環。 |

**目前依 AL-1.4 方案 I，優先推進 I1 First Mind，再邁向 I2 First Genesis。** 先驗證有限個體記憶能否支持持續學習、主動求知、因果預測與經驗修正，再整合成可持續運行的微型世界。此階段允許無畫面、低成本具身與有限語言；高擬真生成保留為原有的長期目標。

### 核心架構

依據 [AL-1.4 架構鎖定規格](docs/ARCHITECTURE_LOCK.md)，GENESIS 區分世界事實、個體認知、學習模型及觀測呈現：

- **World Core / GSC**：維護世界狀態、規則、時間、事件與版本歷史，管理資源與因果順序，驗證並提交有效的世界變更。
- **World Learning / Individual**：個體只使用自己的合法觀測、行動與實際回饋，更新私有記憶、信念與預測模型。個體的信念、模型預測與世界已提交事實分開管理。
- **Observation / Studio**：以不同感測器、攝影機與呈現方式觀測世界；視覺品質不決定個體身分或世界狀態。

五個能力域共享世界表示，按研究證據逐步整合：

| 能力域 | 職責 |
|---|---|
| **G1 · 語意** | 概念理解、意圖、交流與情境規劃 |
| **G2 · 幾何** | 可編輯功能結構、造型、具身與碰撞幾何 |
| **G3 · 外觀** | 材質、光影、渲染與感測呈現 |
| **G4 · 動態** | 動作控制、接觸、運動、物理與變形 |
| **G5 · 自主** | 個體狀態、情緒、記憶、目標、決策與適應 |

個體可以採用獨立模型、共享模型或混合方法；例如 [JEPA 預測表示與凍結 LLM](https://github.com/Yojui-Zhang/GENESIS/blob/0061b282f14b0f248401fd7d8b06a1d97710be99/research/i1_jepa_individual_brain_review/README.md) 是待驗證的個體認知候選，分別用於內部預測與語意規劃，尚未採納為核心架構。

### 目前狀況與進度

*研究快照：2026-12-26。主線基準為 [`fcbde66`](https://github.com/Yojui-Zhang/GENESIS/commit/fcbde6610abfccebcaf9d721c39286f4e956f990)，下列獨立研究分支成果另行記錄。*

**主線已有可操作的研究原型：**

- **世界及物理**：原生 C++ 單軸物理測件已在 4,215 個狀態的限定測試中驗證彈性回復、永久伸長與歷史重播；另有事件歷史、世界分支和觀測分離的限定原型。
- **造物與呈現**：已有條件式幾何、服裝、配件、接觸檢查、材質與預覽渲染等研究原型。[Studio](docs/STUDIO.md) 可操作部分案例；三維網格敏感度[尚未通過驗收](docs/WF3B.md)，其結果用於分析改進。
- **個體與學習**：已有有限記憶、私有觀測、跨操作預測和反證實驗。目前主線集中驗證私有經驗如何改變個體下一步的選擇。

**近期獨立研究成果（未併入主線）：**

| 研究 | 結果及狀態 |
|---|---|
| [VRD01 · 互動式虛擬路徑資料](https://github.com/Yojui-Zhang/GENESIS/blob/1b96a43ce67453e10aa59d083ce2996d7072ecdb/research/i1_virtual_route_data/RESULT_CLOSE.md) | 32 組路徑試驗（含前置教學）、3,704 個實際模擬步，驗證命令到本人回饋的資料流程；完成限定資料來源驗證。 |
| [VRD02 · 自選回饋與條件學習](https://github.com/Yojui-Zhang/GENESIS/blob/ae78a74a9ecbafe94943bf28ab0f3724d3aba3ec/research/i1_virtual_route_recurrence/RESULT_CLOSE.md) | 16,182 個模擬步、390 次返回任務，驗證個體可根據自身已選動作的後果更新經驗並改變選擇。情境分離策略整體與共享統計基線平手，且未通過部分退化限制，因此未採用該策略。 |
| [VSI01 · 馬達主動辨識](https://github.com/Yojui-Zhang/GENESIS/blob/989eaf4ea06aa45dfd85bc9e7b36852d7a367391/research/i1_virtual_servo_inquiry/RESULT_CLOSE.md) | 48 次分策略試驗、180 個馬達模擬步。主動探查完整預測 8/12 個兩步軌跡，固定探查各為 4/12；其餘保留未知。與同資訊精確解析基線平手，完成新機制資料來源驗證。 |
| [VAC01 · 連續在線適應控制](https://github.com/Yojui-Zhang/GENESIS/blob/12cf54c97de8abd5209f8deb8b23e5fd8dc21579/research/i1_virtual_adaptive_control/RESULT_CLOSE.md) | 60 組連續控制試驗、1,440 個模擬步，10 項事前效益判準均通過。保留經驗使限定面板的累積追蹤誤差較清空記憶降低 8.95%、較固定模型降低 30.50%；收益集中在同一對應參數族，與近期記憶平手且強解析基線更佳。完成限定記憶效益驗證，未採納新演算法。 |
| [XMT01 · 跨機制經驗遷移](https://github.com/Yojui-Zhang/GENESIS/blob/43ec4b5cfc637b99acd8b9eb8932d04ca5672365/research/i1_cross_mechanism_transfer/RESULT_CLOSE.md) | 首次物理碰撞及感測通過，後續因通訊協定實作錯誤中止，遷移效益尚未驗證。 |
| [JCO01 · 主動辨識關節因果結構](https://github.com/Yojui-Zhang/GENESIS/blob/a36063fb925a024993f2d87a21e3daecee7cf828/research/i1_joint_causal_order/RESULT_CLOSE.md) | 90 條行動軌跡、450 個模擬步。自選查證成功 12/18、固定查證各 11/18、無查證 9/18；九組同史異果對照全部成立，未知完整保留。相同付費步數但實際運動量不同，與同資訊解析基線平手；驗證限定關節因果組合能力，未採納新演算法。 |

上述為限定條件下的模擬研究、工程原型及可追溯證據。I1 First Mind、I2 First Genesis 及兩項終局目標尚未完成正式驗收。

### 研發路線

| 階段 | 研究重點 | 狀態 |
|---|---|---|
| I0 | 架構、資料契約、有限記憶及基礎工程 | 已建立研究基礎 |
| **I1 · First Mind** | 持續學習、經驗保持與修正、主動求知、資源調度、自我模型 | **當前重點** |
| I2 · First Genesis | 可操作、持久的微型世界；個體學習、重啟、分支及無語言評估 | 下一階段 |
| I3–I4 | 經驗發展、情緒與競爭目標、多個體互動及具身遷移 | 規劃中 |
| I5 | 外部具身、寫實引擎與原終局驗收整合 | 長期方向 |

詳細研發順序、實驗門檻和分支紀錄見 [研發計畫](PROJECT_PLAN.md)、[交接文件](HANDOFF.md)、[研究歷史](RESEARCH_HISTORY.md) 與 [分支索引](docs/BRANCH_MAP.md)。

### 快速開始

建議使用 Linux x86-64。準備 Git、Bash、支援 C++17 的 g++、pkg-config、Qt 5 Core、SQLite 3 與 jsoncpp 開發檔。以下測試可在無圖形介面的 CPU 主機執行，不需要 Python、CUDA 或模型權重。

```bash
git clone https://github.com/Yojui-Zhang/GENESIS.git
cd GENESIS
bash scripts/test_world_axial.sh
```

成功時末行包含 `PASS samples=4215`。若有桌面環境及 Qt 5 Widgets、Qt 5 OpenGL 和系統 OpenGL 開發檔，可執行 `bash scripts/studio.sh --axial`。首次啟動會編譯。切換 125 和 317 MPa，將滑桿拖到卸載終點，觀察兩件試片的殘餘伸長。

### 資源導覽

| 想做的事 | 入口 |
|---|---|
| 操作介面與案例 | [Studio 操作、截圖與所需產物](docs/STUDIO.md) · [單軸測件](docs/WF3A.md) · [世界回放與分支](docs/WORLD_REVIEW.md) |
| 理解專案 | [需求與終局目標](docs/REQUIREMENTS.md) · [架構 AL-1.4](docs/ARCHITECTURE_LOCK.md) · [研發計畫](PROJECT_PLAN.md) |
| 研究與決策 | [分支索引](docs/BRANCH_MAP.md) · [研究歷史](RESEARCH_HISTORY.md) · [來源與研究取捨](docs/SOURCES.md) · [交接](HANDOFF.md) |
| 世界學習 | [模型規模與合成觀測反推實驗](docs/PHASE1.md) |
| 訓練與部署 | [環境及資料準備](TRAINING.md) · [四域訓練與原生部署](docs/NATIVE_TRAINING.md) · [設定](configs/) |
| 三維造物 | [真實掃描](docs/P0_SURFACE.md) · [深度重建](docs/P0_DEPTH.md) · [造型實驗](docs/G2_ED.md) · [條件式幾何](docs/G2_SECTIONS.md) |
| 服裝與接觸 | [資料來源](docs/GARMENT_DATA.md) · [服裝及骨架](docs/OUTFIT.md) · [碰撞驗證](docs/CONTACT.md) |
| 閱讀原始碼 | [C++ 執行層](native/) · [Python 訓練與評測](genesis_lite/) · [腳本](scripts/) · [測試](tests/) |

完整預訓練權重、外部資料集及多數本機研究產物需另行準備，並遵守各自的版本、來源與授權條件。

### 參與及授權

歡迎透過 [GitHub Issues](https://github.com/Yojui-Zhang/GENESIS/issues) 提出問題或可重現案例，請附上提交版本、環境、指令及實際結果。提交前請閱讀[貢獻指引](CONTRIBUTING.md)，勿附私人資料、憑證、權重或受限資產。

目前倉儲尚未指定專案授權條款。公開可見不代表已授予開源使用權。重用、修改或散布前請向作者確認授權。第三方程式、模型及資料各自適用其原授權。

---

<a id="en"></a>

## English

### Research objectives

GENESIS aims to build a **persistent world that can learn autonomously and evolve over time**. The world has its own state, physical rules, causal relationships and history. Within it, individuals accumulate experience through perception, memory, prediction, decision-making and action, maintaining their identities and adapting to change. Text, images, 3D models and other sensor outputs are different ways to observe and represent the same world.

Two equally important long-term milestones are defined in the [MAB-1.1 requirements and acceptance criteria](docs/REQUIREMENTS.md):

| Milestone | Objective |
|---|---|
| **M1 · Photorealistic generation** | Create editable 3D objects with consistent materials, lighting and motion, and match or exceed the designated high-quality image and video generation benchmarks (Seedance / MiniMax H3) under comparable evaluation conditions. |
| **M2 · Autonomous world** | Sustain a world independently of camera observation, with a verifiable closed loop connecting individual perception, memory, emotion, goals, action and communication to physical interactions among objects. |

**Under AL-1.4, Plan I, the current priority is I1 First Mind, followed by I2 First Genesis.** First, investigate whether bounded personal memory supports continual learning, active inquiry, causal prediction and experience-driven revision. Then integrate these capabilities into a persistent miniature world. Headless, low-cost embodiment and limited language are appropriate at this stage; high-fidelity generation remains a long-term objective.

### Core architecture

The [AL-1.4 architecture specification](docs/ARCHITECTURE_LOCK.md) separates world facts, individual cognition, learning models and observation:

- **World Core / GSC:** Maintain world state, rules, time, events and versioned history; coordinate resources and causal ordering; validate and commit world changes.
- **World Learning / Individual:** Each individual uses its own authorized observations, actions and actual feedback to update private memory, beliefs and predictive models. Individual beliefs and model predictions are kept separate from committed world facts.
- **Observation / Studio:** Observe the world through different sensors, cameras and representations. Visual fidelity does not determine individual identity or world state.

Five capability domains share a world representation and are integrated progressively as evidence supports them:

| Domain | Responsibility |
|---|---|
| **G1 · Semantics** | Conceptual understanding, intent, communication and scenario planning |
| **G2 · Geometry** | Editable functional structures, shape, embodiment and collision geometry |
| **G3 · Appearance** | Materials, lighting, rendering and sensory representation |
| **G4 · Dynamics** | Motion control, contact, movement, physics and deformation |
| **G5 · Autonomy** | Individual state, emotion, memory, goals, decisions and adaptation |

Individuals may use independent, shared or hybrid models. For example, [JEPA predictive representations and frozen LLMs](https://github.com/Yojui-Zhang/GENESIS/blob/0061b282f14b0f248401fd7d8b06a1d97710be99/research/i1_jepa_individual_brain_review/README.md) are candidates for individual prediction and semantic planning, respectively. They have not been adopted as the core architecture.

### Current status and progress

*Research snapshot: 2026-12-26. The main-branch baseline is [`fcbde66`](https://github.com/Yojui-Zhang/GENESIS/commit/fcbde6610abfccebcaf9d721c39286f4e956f990). Independent research results are identified separately below.*

**Established research prototypes on main:**

- **World and physics:** A native C++ axial test has verified elastic recovery, permanent elongation and replay across 4,215 states in a bounded test. Further prototypes cover event history, world branching and separation of observation from state.
- **Generation and presentation:** Research prototypes cover conditional geometry, clothing, accessories, contact checks, materials and preview rendering. [Studio](docs/STUDIO.md) provides access to selected examples. The [3D mesh sensitivity study](docs/WF3B.md) has not met its acceptance criteria; its results guide further development.
- **Individual cognition and learning:** Existing experiments address bounded memory, private observation, cross-operation prediction and counterexamples. The current main research focus is how private experience changes an individual's next choice.

**Recent independent research results (not merged into main):**

| Research | Result and status |
|---|---|
| [VRD01 · Interactive virtual route data](https://github.com/Yojui-Zhang/GENESIS/blob/1b96a43ce67453e10aa59d083ce2996d7072ecdb/research/i1_virtual_route_data/RESULT_CLOSE.md) | 32 route trials (including prior teaching) and 3,704 actual simulation steps verified the command-to-personal-feedback data flow, qualifying a bounded data source. |
| [VRD02 · Self-selected feedback and conditional learning](https://github.com/Yojui-Zhang/GENESIS/blob/ae78a74a9ecbafe94943bf28ab0f3724d3aba3ec/research/i1_virtual_route_recurrence/RESULT_CLOSE.md) | 16,182 simulation steps and 390 return tasks verified that an individual can update experience from the consequences of its own selected actions and change subsequent choices. The context-specific policy tied the pooled-statistics baseline overall and exceeded some degradation limits, so it was not adopted. |
| [VSI01 · Active motor identification](https://github.com/Yojui-Zhang/GENESIS/blob/989eaf4ea06aa45dfd85bc9e7b36852d7a367391/research/i1_virtual_servo_inquiry/RESULT_CLOSE.md) | 48 policy trials and 180 motor simulation steps. Active inquiry correctly predicted 8 of 12 complete two-step trajectories versus 4 of 12 for each fixed inquiry; the remainder were left unknown. It tied an exact same-information analytical baseline, qualifying a new mechanism-specific data source. |
| [VAC01 · Continuous online adaptive control](https://github.com/Yojui-Zhang/GENESIS/blob/12cf54c97de8abd5209f8deb8b23e5fd8dc21579/research/i1_virtual_adaptive_control/RESULT_CLOSE.md) | 60 continuous control trials and 1,440 simulation steps passed all ten preregistered benefit criteria. Retained experience reduced aggregate tracking error by 8.95% versus cleared memory and 30.50% versus a fixed model in the bounded panel; gains were concentrated in one matched parameter family, with a tie against recent memory and a stronger analytical baseline performing better. Bounded memory benefit verified; no algorithm adopted. |
| [XMT01 · Cross-mechanism experience transfer](https://github.com/Yojui-Zhang/GENESIS/blob/43ec4b5cfc637b99acd8b9eb8932d04ca5672365/research/i1_cross_mechanism_transfer/RESULT_CLOSE.md) | The first physical collision and observation passed; a protocol implementation error stopped the experiment before transfer efficacy could be assessed. |
| [JCO01 · Active identification of causal joint structure](https://github.com/Yojui-Zhang/GENESIS/blob/a36063fb925a024993f2d87a21e3daecee7cf828/research/i1_joint_causal_order/RESULT_CLOSE.md) | 90 trajectories and 450 simulation steps. Adaptive inquiry succeeded in 12/18 cases, each fixed inquiry in 11/18, and neutral inquiry in 9/18. All nine identical-history/different-outcome controls passed with uncertainty preserved. Paid step counts were equal, but physical movement varied; the exact same-information baseline tied. Bounded causal composition verified; no algorithm adopted. |

These are bounded simulation studies, engineering prototypes and traceable evidence. Formal acceptance of I1 First Mind, I2 First Genesis and both long-term milestones remains outstanding.

### Development roadmap

| Phase | Research focus | Status |
|---|---|---|
| I0 | Architecture, data contracts, bounded memory and foundational engineering | Research foundation established |
| **I1 · First Mind** | Continual learning, experience retention and revision, active inquiry, resource scheduling and self-modeling | **Current priority** |
| I2 · First Genesis | A persistent, interactive miniature world; individual learning, restart, branching and non-language evaluation | Up next |
| I3–I4 | Experiential development, emotion, competing goals, multi-individual interaction and embodiment transfer | Planned |
| I5 | External embodiment, photorealistic engines and integration with the original acceptance objectives | Long-term direction |

See the [research plan](PROJECT_PLAN.md), [handover](HANDOFF.md), [research history](RESEARCH_HISTORY.md) and [branch map](docs/BRANCH_MAP.md) for the detailed sequence, evaluation criteria and branch records.

### Quick start

Use Linux x86-64 with Git, Bash, a C++17-capable g++, pkg-config and development files for Qt 5 Core, SQLite 3 and jsoncpp. This headless CPU test needs no Python, CUDA or model weights.

```bash
git clone https://github.com/Yojui-Zhang/GENESIS.git
cd GENESIS
bash scripts/test_world_axial.sh
```

Look for `PASS samples=4215` on the last line. On a desktop with Qt 5 Widgets, Qt 5 OpenGL and system OpenGL development files, run `bash scripts/studio.sh --axial`. The first launch builds Studio. Compare 125 and 317 MPa and drag the slider to the end of unloading to see the difference in permanent elongation.

### Resources

Most detailed research notes are in Traditional Chinese.

| Goal | Start here |
|---|---|
| Explore the demos | [Studio and required assets](docs/STUDIO.md) · [Axial test](docs/WF3A.md) · [Replay and branches](docs/WORLD_REVIEW.md) |
| Understand the project | [Requirements](docs/REQUIREMENTS.md) · [Architecture AL-1.4](docs/ARCHITECTURE_LOCK.md) · [Research plan](PROJECT_PLAN.md) |
| Review research and decisions | [Branch map](docs/BRANCH_MAP.md) · [Research history](RESEARCH_HISTORY.md) · [Sources and decisions](docs/SOURCES.md) · [Handover](HANDOFF.md) |
| World learning | [Model sizing and inference from synthetic observations](docs/PHASE1.md) |
| Train and deploy | [Setup and data](TRAINING.md) · [Training and native deployment](docs/NATIVE_TRAINING.md) · [Configs](configs/) |
| Study geometry | [Scans](docs/P0_SURFACE.md) · [Depth](docs/P0_DEPTH.md) · [Shape experiments](docs/G2_ED.md) · [Conditional geometry](docs/G2_SECTIONS.md) |
| Explore clothing and contact | [Data sources](docs/GARMENT_DATA.md) · [Outfits and rigs](docs/OUTFIT.md) · [Collision checks](docs/CONTACT.md) |
| Browse the code | [C++ runtime](native/) · [Python training and evaluation](genesis_lite/) · [Scripts](scripts/) · [Tests](tests/) |

Complete pretrained weights, external datasets and most local research artifacts must be obtained separately, subject to their own versions, provenance and licensing terms.

<a id="license"></a>

### Contributing and license

Report reproducible problems through [GitHub Issues](https://github.com/Yojui-Zhang/GENESIS/issues). Include the commit, environment, command and observed result. Read the [contribution guide](CONTRIBUTING.md) before submitting changes. Keep private data, credentials, weights and restricted assets out of submissions.

No project license has been specified yet. Public visibility alone does not grant an open-source license. Please contact the author before reusing, modifying or redistributing the code. Third-party software, models and datasets retain their own terms.
