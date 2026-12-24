# GENESIS 主控交接

**[Dot 下一班](#dot) 接手 P1 准入前審查，Codex 保留主線與放行裁決。** 先讀 [AGENTS](AGENTS.md)、[當期主線](PROJECT_PLAN.md)、[分支、實驗與資料索引](docs/BRANCH_MAP.md) · [主控收件](RESEARCH_HISTORY.md#i1-evidence)。[AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md) 不變。前一班的派工與分支建立步驟已失效。

**恢復點**　舊輪交班 a72a268，Dot [287037b](https://github.com/Yojui-Zhang/GENESIS/tree/287037baa0a84a286c5c09a779128df4da5e5ab9) 留作工程證據與相容研究基準。不要在已交回分支續寫。正式 I1 未通過，[P0 隔離驗證](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14/docs/I1_PROJECTION.md) 已收件，[P1](docs/I1_AUTHORITY.md) 已有兩項設計反方意見，隔離分支 console/i1-intent-wire 的 e560207 僅驗終止式回合。隔離分支 console/i1-live-round 的 3120237 已驗有限[活程序通訊](https://github.com/Yojui-Zhang/GENESIS/blob/3120237/docs/I1_LIVE_ROUND.md)。已查舊請求，請求層已限定收件，不重跑 P0，不執行 J2。舊 Dot 分支 87a959d 及原 HOLD 均保留。

- [R16 原派工](docs/R16/DISPATCH.md)已收件，N、Q、I 保留各自封版，不重新領件。R17-P、R18-G2-P 已有限結案。R18-D 在正式執行之前停止，P01 未建立，A/C 均無結果。收據不代表全機狀態。
- 僅就 R18-D，在發起人明示恢復後審查新增證據。必須符合 [P01 原限制](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R18/deployment/P01.md)，禁止以重開預檢、改名、換機或自動重試繞過。恢復審查與准許執行是兩次不同裁決。
- [A3](docs/A3_SOURCE_REVIEW.md) 缺跨環境持續關係、失效反例及獨立來源，維持 HOLD。原 A4、P1F、B42、正式 G5 升級及大型訓練未放行。[歷史實驗](RESEARCH_HISTORY.md)與[前一版交接](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/HANDOFF.md)只供追溯。
- main 只同步可公開的提交。dot/r16-control-20261223 與 dot/r18-g2-d-20261223 保留為停止點，分支原件用提交 SHA 追溯。dot/continuous-research-20261223 含本機限定歷史，不得整支推送。

## 接手與分工

只需讀[排程與架構表](PROJECT_PLAN.md)、本頁及該題的[來源判斷](docs/SOURCES.md)。發現分支進度與排程不同，先比對 base、提交與證據，不能從分支名推定已採用。

```text
G1 意圖與功能 → G2 部件與幾何 → G3 物質與外觀
                                      ↓
私有感知 → G5 記憶、情緒與行動提案 → G4 物理候選
   ↑                                  ↓
已提交快照 ← GSC 驗證後唯一提交，拒絕則保留原狀
   └→ Studio / Cinema 純觀測只讀
```

這是責任圖，完成度以各項證據為準。世界學習可讀觀測及來源，個體信念、研究假設均不可直寫事實。C++ 正式運行，Python 離線訓練評測，共享計算或權重仍受 AL-1.4 約束。

<a id="dot"></a>

## Dot 本班交接 · P1 v1 實庫准入前審查

**本班只回答一個決策問題。** 能否在不複製交易核心、不更改 v1 格式、不接觸舊庫的前提下，安全提出一次隔離新根試驗？交回「建議准入」或「暫緩及最小阻礙」均可結案。主控另行決定能否執行。本文件不授權開庫。

### 起點與範圍

- 先核對遠端 main 的本頁、[P1 裁決](docs/I1_AUTHORITY.md#p1-版本分派與反方)及 [來源](docs/SOURCES.md)。使用 [dot/i1-v1-admission-01](https://github.com/Yojui-Zhang/GENESIS/tree/dot/i1-v1-admission-01) 的獨立工作樹。該支從 [712e458](https://github.com/Yojui-Zhang/GENESIS/blob/712e4584df990bafc8f4f7413909407c9efdf0c8/docs/I1_ROW_PATH.md) 帶入本輪治理文件。核對 712e458 是祖先，記錄開始 SHA、現有提交、未提交修改和資源占用。同名分支已有工作先讀進度，勿重設或覆蓋。只推自己的研究分支。
- 712e458 已驗四根、八筆 C/R 及 50 個拒絕，未驗實庫或施力。[上一輪 Dot 研究](RESEARCH_HISTORY.md#i1-dot-return)已收件。不重跑 P0、不增列同類合成矩陣。AGENTS、正式計畫、架構、主控工作樹、模型、舊紀錄及放行權由主控保留。
- 可讀原始碼、已公開證據與官方技術資料，可在研究分支編寫未啟用的最小 C++ 候選差異、編譯及測試不開庫的純函式。禁止開啟或建立任何專案 SQLite 庫，含記憶體庫、暫存新庫及舊庫副本。不得跑會自動建庫的 CLI、測試或全套腳本，不得執行 J2、改舊 solver、另建 writer、下載資料、使用第二主機或自簽放行。每組單 CPU、90 秒、暫存 8 MiB，預登對照與退出條件，工程修正最多三次。

### 工作順序與驗收

| 優先 | 要查的接點 | 交付與否決條件 |
|---|---|---|
| 1 新建身分 | `native/world/axial_contact.hpp` 的 Db、World::create、建構式，及 `committed_projection.hpp` 的 AxialSource | 畫出保留路徑、關閉、重新開啟、建立 manifest、交給監督端的實際順序。至少給一個會誤認實例的時序，對比最小修正。禁止只用同名、內容摘要、保留 fd 或協作鎖推論同一連線。說明可信目錄假設及哪些證據只能實測。 |
| 2 唯讀一致性 | 同一 World 的 policy、verifiedRows、verify 與 `reconcile.hpp` 的 Inquiry | 標出讀取權、實例、manifest、頭、原鍵及額度必須共用的快照邊界。給出跨快照混讀的反例及最小修正。查無、撤權或無法確認不能重送，對帳不能進 submit。 |
| 3 故障與退出 | Tx、World::submit、Broker::apply、IntentWire::exchange | 一張表列等鎖後換頭／撤權、忙鎖、追加前後失敗、回滾結果未知、提交後回覆或稽核失敗。逐項列能確認的列數、未知時處置、禁止重試與回退證據。確認鎖內無 IPC。不得以例外推斷已回滾。 |
| 4 合併判斷 | 將上述結果合成一條可審查路徑 | 交最小候選差異或具體阻斷證據，以及尚未執行的 v1 試驗計畫。寫明全新隔離根、資源上限、失敗注入、預期列數與摘要、唯讀對帳、停止及回退方法。若必須複製權威、改舊格式或無法隔離舊庫，建議暫緩。 |

### 自主續研與交回

每項完成即提交、推送並核對遠端，不必等主控逐項回覆。前項受阻時仍可做獨立項，標明依賴。提早完成可另開 `dot/i1-v1-*` 子分支，優先檢查活回合一次性移交與失敗銷毀，或用既有公開證據反駁擬議方案。也可提出其他 I1 問題，先說明哪一項結果會改變准入或學習判斷。沿用相同權限，不得以切分支繞過限制。相同假設三組不同對照無益即停。沒有可改變決策的獨立問題時交回，不為填滿工時增加工具或重複報告。

在研究分支只維護一份 `docs/I1_V1_ADMISSION_RETURN.md`。逐項記錄基準、分支、依賴、程式位置、判斷、反例、命令、成本、已驗／失敗／未驗與回退點。交回訊息附最終遠端 SHA、可單獨採納的最小差異、尚需主控裁決的項目。若涉及外部來源，在同份紀錄列原始連結、取捨與重查條件，由主控決定是否更新來源表。禁止自行合併 main。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
