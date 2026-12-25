# GENESIS 主控交接

**[Dot 03 已交回](#dot)，由主控接手。** 先讀 [AGENTS](AGENTS.md)、[當期主線](PROJECT_PLAN.md)、[分支、實驗與資料索引](docs/BRANCH_MAP.md) · [主控收件](RESEARCH_HISTORY.md#i1-evidence)。[AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md) 不變。前一班的派工與分支建立步驟已失效。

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

## Dot 03 結案與主控恢復點

原派工 [a19db8c](https://github.com/Yojui-Zhang/GENESIS/blob/a19db8c/HANDOFF.md#dot) 作廢。研究支 [12a5693](research/i1_evidence_03/README.md) 封存，六次提交僅一份紀錄。主控接回，Dot 未派工。下次通知時按當時 main 與新證據另建工作樹，不在原支續寫。

**恢復條件**　[主控覆核](RESEARCH_HISTORY.md#dot03)與[來源取捨](docs/SOURCES.md)。不聯絡作者、不重試受阻目錄、不追加第四來源、不採集。若有新增合法根清單，先核全嘗試分母、本人早期讀值可用上界、決策前資訊、事前已接受計畫和事後獨立結果。能支持配對才重審 03B，03C 另需獨立測試根。預測證據不得跨越 P1，也不能替代行動對照。保留 [57d138b](https://github.com/Yojui-Zhang/GENESIS/tree/57d138b/research/i1_memory_read) 與 [cc10c86](https://github.com/Yojui-Zhang/GENESIS/tree/cc10c86/research/i1_binding_read) 各自的適用界線。

**主控 · 環境與執行。** [ENV-AC02 交接](https://github.com/Yojui-Zhang/GENESIS/blob/6b3f412/research/i1_native_env_reassessment/CENTRAL_HANDOFF_20261225.md) 已收。共享機不改 Apport、日誌、權限、CUDA 或套件，不重跑兩次 VM 停止點。只有新增可核證的隔離與所有可歸屬輸出硬界才重新評估。優先利用現成專用環境，換機或換執行方式另審授權，不能移用舊許可。不得靠事後清理或放寬成本口徑通過。

[原 A–C](https://github.com/Yojui-Zhang/GENESIS/blob/31a722d/research/i1_v1_supervisor_ac/README.md) 只適用 f470d18 原樹及指定環境。每階段單核、編譯與執行合計至多 90 秒、總輸出 8 MiB，包含 helper、錯誤、開啟但已刪檔案及宿主輸出。實占及表觀分開核算。未證全部先決條件前不建庫、不連結、不試跑。合格後仍須 A 收據通過才 B，B 通過才 C，未知即停。D–F、IPC、J2 及舊世界不放行。即使通過，也只證管理交易，不證私史學習。依 PROJECT_PLAN 的 P1 行動門檻另審。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
