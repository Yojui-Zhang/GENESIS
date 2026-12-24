# GENESIS

[繁體中文](#zh) · [English](#en) · [Studio](docs/STUDIO.md) · [Roadmap](PROJECT_PLAN.md) · [Branch map / 分支索引](docs/BRANCH_MAP.md) · [Sources / 研究取捨](docs/SOURCES.md) · [Handover / 交接](HANDOFF.md) · [License](#license)

<a id="zh"></a>

## 繁體中文

**GENESIS 是一項早期的生成式世界模型研究。** 我們想讓使用者從文字、設計圖或功能需求建立可編輯的三維物件，讓物件在世界裡持續變化，並能從不同角度回看同一件事。

例如，一個中空零件受力時，孔洞會如何變形？只看卸載後的形狀，能推斷它的材質嗎？GENESIS 正在研究如何把造物、物理計算和觀測資料放在一起，讓這類問題可以實際驗證。

![GENESIS Studio — 原件與放大位移對照 / Original geometry and magnified displacement](docs/studio/wf3b-pull.png)

*Studio 研究畫面。左側是生成件，右側是合成拉伸試驗的位移，放大 5,000 倍。顏色代表位移量。此案例需要本機研究產物。*

現階段優先研究個體如何在有限記憶下持續學習。微型世界與自主個體仍在研發，高擬真生成保留為長期目標。

### 目前能做什麼？

- **可直接試用**　原生 C++ 測件可比較彈性回復與永久伸長，並重播載入歷史。
- **需另備資料**　已有條件式幾何生成、服裝及配件、碰撞檢查、世界分支與三維拉伸等獨立原型。三維網格敏感度[未通過驗收](docs/WF3B.md)，結果僅供診斷。
- **研究目標**　跨領域共享學習、從觀測推斷未知機制、長期自主世界及超擬真影片仍待驗證。倉儲不含完整預訓練模型、資料集或本機實驗輸出。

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
| 世界學習 | [模型規模與合成觀測反推實驗](docs/PHASE1.md) |
| 訓練與部署 | [環境及資料準備](TRAINING.md) · [四域訓練與原生部署](docs/NATIVE_TRAINING.md) · [設定](configs/) |
| 三維造物 | [真實掃描](docs/P0_SURFACE.md) · [深度重建](docs/P0_DEPTH.md) · [造型實驗](docs/G2_ED.md) · [條件式幾何](docs/G2_SECTIONS.md) |
| 服裝與接觸 | [資料來源](docs/GARMENT_DATA.md) · [服裝及骨架](docs/OUTFIT.md) · [碰撞驗證](docs/CONTACT.md) |
| 閱讀原始碼 | [C++ 執行層](native/) · [Python 訓練與評測](genesis_lite/) · [腳本](scripts/) · [測試](tests/) |

### 參與及授權

歡迎透過 [GitHub Issues](https://github.com/Yojui-Zhang/GENESIS/issues) 提出問題或可重現案例，請附上提交版本、環境、指令及實際結果。提交前請閱讀[貢獻指引](CONTRIBUTING.md)，勿附私人資料、憑證、權重或受限資產。

目前倉儲尚未指定專案授權條款。公開可見不代表已授予開源使用權。重用、修改或散布前請向作者確認授權。第三方程式、模型及資料各自適用其原授權。

---

<a id="en"></a>

## English

**GENESIS is an early-stage research project on generative world models.** The goal is to create editable 3D objects from text, drawings or functional requirements, let them change over time, and revisit the same event from different viewpoints.

Current research focuses on continual learning with bounded private memory in a minimal interactive world. Photorealistic generation remains a long-term goal.

How does the opening in a hollow part change under load? Can its shape after unloading tell us what material it is made of? We use questions like these to test how geometry generation, physical simulation and observation can inform one another.

*The Studio screenshot above compares a generated part with its displacement under a synthetic load. Displacement is magnified 5,000 times and encoded by color. This particular view requires local research artifacts.*

### What works today?

- **Try it now** — A native C++ experiment compares elastic recovery with permanent elongation and supports replay.
- **Requires separate assets** — Research prototypes cover conditional geometry, clothing, accessories, collision checks, branching histories and 3D deformation. The [3D mesh sensitivity study](docs/WF3B.md) failed its acceptance criteria. Use those results for diagnostics only.
- **Research goals** — Shared learning across domains, inference of unknown mechanisms, long-running autonomous worlds and photorealistic video remain unverified. Pretrained weights, datasets and local experiment outputs are excluded.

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
| Understand the project | [Requirements](docs/REQUIREMENTS.md) · [Architecture](docs/ARCHITECTURE_LOCK.md) · [Research plan](PROJECT_PLAN.md) |
| World learning | [Model sizing and inference from synthetic observations](docs/PHASE1.md) |
| Train and deploy | [Setup and data](TRAINING.md) · [Training and native deployment](docs/NATIVE_TRAINING.md) · [Configs](configs/) |
| Study geometry | [Scans](docs/P0_SURFACE.md) · [Depth](docs/P0_DEPTH.md) · [Shape experiments](docs/G2_ED.md) · [Conditional geometry](docs/G2_SECTIONS.md) |
| Explore clothing and contact | [Data sources](docs/GARMENT_DATA.md) · [Outfits and rigs](docs/OUTFIT.md) · [Collision checks](docs/CONTACT.md) |
| Browse the code | [C++ runtime](native/) · [Python training and evaluation](genesis_lite/) · [Scripts](scripts/) · [Tests](tests/) |

### Contributing

Report reproducible problems through [GitHub Issues](https://github.com/Yojui-Zhang/GENESIS/issues). Include the commit, environment, command and observed result. Read the [contribution guide](CONTRIBUTING.md) before submitting changes. Keep private data, credentials, weights and restricted assets out of submissions.

<a id="license"></a>

### License

No project license has been specified yet. Public visibility alone does not grant an open-source license. Please contact the author before reusing, modifying or redistributing the code. Third-party software, models and datasets retain their own terms.
