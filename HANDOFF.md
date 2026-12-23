# GENESIS 主控交接

**Dot 當班，M05、M06、C01 已結案，接續 R01。** 先讀[唯一排程](PROJECT_PLAN.md)、[主控覆核](docs/R16/FINAL_REVIEW.md)及[原暫停交接](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/HANDOFF_PAUSE_20261223.md)。正式規格仍是 [AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md)。

- [R16 原派工](docs/R16/DISPATCH.md)已收件，N、Q、I 保留各自封版，不重新領件。R17-P、R18-G2-P 已有限結案。R18-D 在正式執行之前停止，P01 未建立，A/C 均無結果。收據不代表全機狀態。
- 僅就 R18-D，在發起人明示恢復後審查新增證據。必須符合 [P01 原限制](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R18/deployment/P01.md)，禁止以重開預檢、改名、換機或自動重試繞過。恢復審查與准許執行是兩次不同裁決。
- [A3](docs/A3_SOURCE_REVIEW.md) 缺跨環境持續關係、失效反例及獨立來源，維持 HOLD。原 A4、P1F、B42、正式 G5 升級及大型訓練未放行。[歷史實驗](RESEARCH_HISTORY.md)與[前一版交接](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/HANDOFF.md)只供追溯。
- main 只同步可公開的提交。dot/r16-control-20261223 與 dot/r18-g2-d-20261223 保留為停止點，分支原件用提交 SHA 追溯。dot/continuous-research-20261223 含本機限定歷史，不得整支推送。

## 當班檢查點：I1-C01

[C01](docs/I1_C01.md) 已完成一次主評與重播；原生時鐘 7 B，64 根、896 回合。混合普通 219/320、洪流 189/320，但按登記費用輸給強事件＋鬧鐘，慢漂/遮光覆蓋不足；未知不假裝陰性。只收工程，停止擴時鐘。下一步為 R01 有獨立強對照的同費自我查證，不以拒絕的策略當先決條件。

## 當班檢查點：I1-M06

[M06](docs/I1_M06.md) 128 根：1,920/1,920 臂回合逐步符合合法全史重算，B12 全撤完全回到原技能；變動場當下卻 0/1,016/8。精確局部撤一張不影響其他站，但 B4 穩定／未變站各損 6.055／5.729 點，拒絕預測升級。已保留全部反例及主評／重播，勿重做。只接續 C01 同軌跡喚醒成本；不自行簽署外部驗證或變更 main。

## 當班檢查點：I1-M05

[協議、程式與原始證據](docs/I1_M05.md)已完成。64 根；額外量測原始 pin 和物理出口並有可辨方向時，名義偏心 96/96，中央同史 0/96；原生不勝四個乾淨前錨的強解析。此為限定模型的工程收件而非學習或正式升級。1 次主評及 1 次重播一致，不需重跑。後續按計畫進行原因未知下的局部撤回、舊技能保持與傳播，不再擴大 M05。下文原 M04→M05 接班步驟作歷史依據，勿重跑原題。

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

本次交出公開研究基準 `c095aeb` 加本交接提交。唯一操作者與續研順序以 [PROJECT_PLAN.md](PROJECT_PLAN.md) 為準。M04 主動選擇比輪詢高 3.96 個百分點，但漏翻 21.48% 超過 20%，不可升級。兩種原因同觀測；上輪 94 項回歸通過。未交付執行中作業，第二主機未分配，未查全機即時負載。

**先核對分支。** 在乾淨的公開工作樹執行下列命令。已有本地分支先比對遠端，保留未推進度；遇到本機限定歷史，另取公開 worktree，不從該歷史分支開發。

```bash
git fetch origin main dot/i1-first-mind
git status -sb
git switch dot/i1-first-mind
git merge-base --is-ancestor c095aeb HEAD
git log -3 --oneline
```

先查 [M04 協議與反例](docs/I1_M04.md)、[私有票差](native/world/local_recheck.hpp)、[生成與計分](scripts/study_local_recheck.py)及[負控](tests/test_local_recheck.py)。需要時用 `bash scripts/test.sh tests/test_local_recheck.py tests/test_attribute_memory.py`。沿用 [驗證規範](CONTRIBUTING.md)，先固定新協議再揭露結果。每段查差異、測試、提交、推送 `git push origin HEAD:refs/heads/dot/i1-first-mind`，核對遠端。不得推送私有歷史或直接改 main。

**完成一題後繼續。** 在當班期間自行裁決研究用途、更新排程、實作下一題，不必等 Codex 逐題分配。停損針對該假設；遇到阻礙先做其他符合依賴的工作。只有交班、明示停止、確實無法推進或需改硬目標、鎖定架構及權限時才交回決策。交班時留下已驗證的分支 tip 與未解問題，主控重新審查再決定是否合併。

交班時停止修改交接範圍，核對工作樹、公開 SHA、未提交內容、進程及資源。只交一筆摘要，列問題、證據與反例、重現命令、未知、回退點、下一決策。接班後再登記唯一操作者、分支、路徑、主機、上限與停損。異機先查占用與隔離，不傳私有歷史。回收後核對原件和資源，不因交班重跑同一題。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
