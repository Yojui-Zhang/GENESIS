# GENESIS 主控交接

**Codex 已接回。Dot 的 12 月 24 日暫停紀錄由本次明示恢復取代，舊試驗不重啟。** 先讀[唯一排程](PROJECT_PLAN.md)、[主控覆核](docs/R16/FINAL_REVIEW.md)及[原暫停交接](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/HANDOFF_PAUSE_20261223.md)。正式規格仍是 [AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md)。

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

## 非同步交接

唯一排程見 [PROJECT_PLAN.md](PROJECT_PLAN.md)。Codex 使用公開 main 的乾淨工作分支；Dot 暫不派工。交回分支 `dot/i1-first-mind` 留在 `87a959d`，詳見[收件裁決](RESEARCH_HISTORY.md)。接手只同步公開提交，切勿從本機限定分支推送。

交班時停止修改交接範圍，核對工作樹、公開 SHA、未提交內容、進程及資源。只交一筆摘要，列問題、證據與反例、重現命令、未知、回退點、下一決策。接班後再登記唯一操作者、分支、路徑、主機、上限與停損。異機先查占用與隔離，不傳私有歷史。回收後核對原件和資源，不因交班重跑同一題。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
