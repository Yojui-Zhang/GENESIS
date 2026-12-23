# GENESIS 主控交接

先讀 [工作指引](AGENTS.md) → [唯一執行排程](PROJECT_PLAN.md) → [AL-1.3](docs/ARCHITECTURE_LOCK.md) → [審查裁決](docs/RESEARCH_DECISION.md)。本頁只描述當前交件，完成後回主控，不另立路線。

## 本批直接派工 · R16

[共同規格、接續規則、停損與回條](docs/R16/DISPATCH.md)。三個研發處各領一支，在獨立工作樹操作。先核分支是否已有進度，不重跑他處，不動舊 A3 分支。主控只於三段結束或提前停損後收總回條，不逐步等候核准。

以下各行可直接交給對應研發處。

- **N／原生研發處**　領取 `r16/native`，遵循 docs/R16/DISPATCH.md。完成 S0 原生介面、S1 保守間隙判定、S2 綁定失效與重用。只改 N 範圍，先封版後跨處核對，交分支、SHA 與回條。
- **Q／獨立驗證處**　領取 `r16/oracle`，遵循 docs/R16/DISPATCH.md。完成 S0 六件重建、S1 剖面可辨識性與反例、S2 矛盾與錯綁測試。禁止先看 N 實作，交分支、SHA 與回條。
- **I／整合審查處**　領取 `r16/integration`，遵循 docs/R16/DISPATCH.md。完成 S0 輸入及收據攔截、S1 失敗對照、S2 兩處封版交叉回歸。等不到交件按缺件路徑完成，交分支、SHA 與回條，不自行合併。

首次領取可在乾淨 clone 執行 `git fetch origin`，再按分支執行對應的 `git switch --track origin/r16/native`、`git switch --track origin/r16/oracle` 或 `git switch --track origin/r16/integration`。已有本機分支時直接核對該分支及對應工作樹，不強制切換或重建。

## A3 暫停點 · 非本批派工

先看[主控來源審核](docs/A3_SOURCE_REVIEW.md)與[入場審核](docs/A3_ENTRY_REVIEW.md)。下一份補證先交跨環境持續關係及失效反例，勿再堆疊無配對來源。R6 的 17 號兩件無接觸卻有相反的間隙判定；三維回接須交合法感測與覆蓋誤差證明，不能用接觸位元或裁判容量代替。僅查新交件、補證與預算異動。舊介面的可達表是主控手推，不代替 Q/N 獨立證明。

2026-12-23 核對時三個 A3 設計分支仍共同指向 f0e518c，沒有新結果。以該版本為共同證據基準，附本排程版本。先核分支 SHA、未提交工作與剩餘行政額；既有交件優先，不重複派工。只做來源文件與紙面可行性審查，不產生確認資料、不實作、不編測、不解封、不訓練、不開 P1F 或 A4。

| 分支 | 本次唯一回條 | 立即停止的例子 |
|---|---|---|
| r15/a3-oracle-design | Q 獨立提交 V 變截面及 B 卸力回復的來源、授權、共同祖先、校準誤差、合法經驗 S 與反例。各族各兩個可辨和兩個不可辨配對根的可行性，含所有允許交互的等價性 | 僅改名、來源重疊、能從費率或時間偷看答案 |
| r15/a3-native-design | N 獨立提交舊四假設控制器的作用可達表、候選計量介面、單位與量化裕度、感測邊界、重置與採集成本，指明哪個已存在的三維介面可承接，或如實報缺 | 正解無法表示、必須取隱藏真值、無獨立物理讀數 |
| r15/a3-adjudication | 對照雙方版本、條件與預算，逐族列出最早反例、強規則上界、同費遮尺與可歸因比較。回報可行、缺證或已證不可行，最終由主控裁決 | 兩族不等價、成本不可比、無可推翻的效果量 |

回條附凍結 SHA、可公開出處、依賴、首個缺口、已耗與剩餘額、停止理由及建議。分支可獨立交回，不自動啟動後續項目。行政與機器核證合計沿用 300 秒／32 MiB 上限，非每處各一份。剩餘未核先不支用。A2 餘額不帶入。2,400 秒／384 MiB 是舊全包提案上界，未放行。

[原始入場約束](https://github.com/Yojui-Zhang/GENESIS/blob/8d5d46f2caf3d9cd58cb5b74278ea7ed26eda713/docs/R15/A3_TRANSFER_DESIGN_ENTRY.md) · [兩族數學反證](https://github.com/Yojui-Zhang/GENESIS/blob/8d5d46f2caf3d9cd58cb5b74278ea7ed26eda713/docs/R15/A3_FEASIBILITY.md) · [R14 復原表](docs/R14/RETURN.md) · [歷史索引](RESEARCH_HISTORY.md) · [舊交接的逐件證據及硬體記錄](https://github.com/Yojui-Zhang/GENESIS/blob/9ebb52cb2aa366b89a66b884840f30bcc1f3bbe0/HANDOFF.md)

## 版本與合併

main 承載共同計畫與已接納內容。研究原件留在 dot/research-rollup-20261223；dot/cognition-first-20261223 已在其歷史內，不重複合入。dot/continuous-research-20261223 含本機限定歷史，禁止整支推送。正式主線只接收可公開且可核對的最小變更。保留 main 原基準 9ebb52c、R14 本機 131655c、研究審查基準 8d5d46f。文件回退以反向提交保留歷史，不能用回退重置試驗或預算。
