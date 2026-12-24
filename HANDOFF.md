# GENESIS 主控交接

**Codex 已接回，[Dot](#dot) 本輪已交回。** 先讀 [AGENTS](AGENTS.md)、[當期主線](PROJECT_PLAN.md)、[分支、實驗與資料索引](docs/BRANCH_MAP.md) · [主控收件](RESEARCH_HISTORY.md#i1-evidence)。[AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md) 不變。前一班的派工與分支建立步驟已失效。

**恢復點**　公開主線交班 a72a268，Dot [287037b](https://github.com/Yojui-Zhang/GENESIS/tree/287037baa0a84a286c5c09a779128df4da5e5ab9) 留作工程證據與相容研究基準。不要在已交回分支續寫。正式 I1 未通過，[P0 隔離驗證](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14/docs/I1_PROJECTION.md) 已收件，[P1](docs/I1_AUTHORITY.md) 已有兩項設計反方意見，隔離分支 console/i1-intent-wire 的 e560207 僅驗終止式回合。隔離分支 console/i1-live-round 的 3120237 已驗有限[活程序通訊](https://github.com/Yojui-Zhang/GENESIS/blob/3120237/docs/I1_LIVE_ROUND.md)。已查舊請求，請求層已限定收件，不重跑 P0，不執行 J2。舊 Dot 分支 87a959d 及原 HOLD 均保留。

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

## Dot 收件與主控恢復點

[Dot 封版索引](https://github.com/Yojui-Zhang/GENESIS/blob/f8068ac6bf024050fa9d3cc67c905bcc08aaec0e/research/i1_review_index/README.md) 共 15 分支、19 項。[裁決](RESEARCH_HISTORY.md#i1-dot-return)僅採研究限制與反例，不整支合併。原[並行任務與自主續研方式](https://github.com/Yojui-Zhang/GENESIS/blob/37b0410/HANDOFF.md#dot)保留，舊題已結束，不重領。下次可開獨立分支先查新依賴，完成後不等合併即可改做有決策價值的獨立問題，只有主控能正式採納。

主控從 console/i1-row-path 的 [712e458](https://github.com/Yojui-Zhang/GENESIS/blob/712e4584df990bafc8f4f7413909407c9efdf0c8/docs/I1_ROW_PATH.md) 接續。只驗純列建構，實庫仍未准入。見 [版本分派與反方](docs/I1_AUTHORITY.md#p1-版本分派與反方)。先核新建檔案與實際連線同一性、唯讀快照及故障退出，不再擴純列樣本。不開庫、不執行 J2。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
