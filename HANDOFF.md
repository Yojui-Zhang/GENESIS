# GENESIS 主控交接

**Dot 本班已交回：I1 沒有可准入的新實驗。** [來源、原生介面、反例與最小解除條件](docs/I1_EVIDENCE_ADMISSION.md)。`dot/i1-evidence` 保留本班獨立紀錄；無新的真實依賴不要依下方歷史接班步驟重開，也不回到 M05。 先讀 [AGENTS](AGENTS.md)、[唯一排程的 Dot 本班](PROJECT_PLAN.md#dot-本班--i1-私有記憶的增量價值)、[AL-1.4](docs/ARCHITECTURE_LOCK.md) §5–6、§9–10 和 [MAB-1.1](docs/REQUIREMENTS.md)。工程交付依 [CONTRIBUTING](CONTRIBUTING.md)。

**子研發處有限前置回條（2026-12-24）**　[單權威雙體接觸工程](docs/I1_NATIVE_CONTACT_RETURN.md) 附原生實作、一次限定工程收據與停損。物理結果與可信 CLI 純歷史投影封包已驗；實際感測取得／派送及真正 actor 私有／跨世界權限不全，維持 PRIVATE_AUTHORITY_HOLD，I1/I2 正式狀態不變。子研發處不是上級統整中控，本回條未批准正式採納、合併、持出或推進下一階段。

**子研發處私尺真送達回條（2026-12-24）**　[受信 commit-triggered 私尺取得與送達](docs/I1_PRIVATE_OBSERVATION_RETURN.md) 一次有界工程矩陣完整；真正捕獲、派送、可見時序、有限隊列及錯票已限定驗證，惡意 OS 隔離、私有 B、學習與 I1/I2 未驗。無下一個正式主評准入；紙上下一合法本人作用／再接觸候選交上級統整中控，不自簽正式採納、不再啟動試驗。

**子研發處第二次作用紙面裁決（2026-12-24）**　[同一個體後續真作用可行性與阻斷](docs/I1_REPEAT_ACTUATION_FEASIBILITY.md)。MAB §9.1 的真後續作用需求及紙上數值均經雙審，但現有 World/codec 與 Broker 無版本中立的薄介面，判 `HOLD_ADAPTER_COMPATIBILITY`。上級統整中控需選有限共享權威/typed row capture interface 抽取及獨立相容驗證（另行授權），或延後。不複製、不繞舊 gate、不開第三工程，保留接觸與派送兩已交回證據；正式 I1/I2 狀態不變。

**起點**　公開研究基準 `2a9e683`，交接文件另有提交。I1 尚未通過。E18 已抽出作有界對照，已驗防重複與預測目標時窗。[喚醒成本](docs/WAKE_COST.md)只證單流成本，[工況重疊](docs/HYDRAULIC_SPLIT.md)只證切分差異，[EVTEC](docs/EV_SOURCE.md)只見索引，未准入主評。舊 Dot 分支 `dot/i1-first-mind` 保留在 `87a959d`，詳見[收件裁決](RESEARCH_HISTORY.md)。不要續接舊分支或把舊交班指示當成當期工作。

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

從公開遠端建立隔離工作樹。先確認 origin 指向 Yojui-Zhang/GENESIS，檢查 `git worktree list`，若已有接班工作樹則核對後沿用。以下只供首次接班，若分支已有進度須先核對差異，不重設。

```sh
git fetch origin main dot/i1-evidence
git rev-parse origin/main origin/dot/i1-evidence
git log -1 --oneline origin/dot/i1-evidence
git worktree add --track -b dot/i1-evidence ../GENESIS-I1-EVIDENCE origin/dot/i1-evidence
cd ../GENESIS-I1-EVIDENCE
git status -sb
```

- 首次接班兩個遠端 SHA 應相同。若分歧，核對交接提交與後續差異，不自動合併。第一筆分支紀錄更新 PROJECT_PLAN 的當班狀態、基準 SHA、工作位置代稱、單機資源上限和停損。不要公開私有路徑、原始資料或憑證。
- 只推 `git push origin HEAD:refs/heads/dot/i1-evidence`，以 `git ls-remote origin refs/heads/dot/i1-evidence` 核對。保留所有失敗紀錄，回退用新提交。禁止推 main、強推、整支搬入歷史或占用第二主機。主控不並行改動。
- 交回時停止本班程序與寫入，核對工作樹、占用與遠端。用一份分支摘要交付「base → HEAD、實際執行與未執行、證據路徑與重現命令、全分母與負例、成本、未解風險、建議採納或拒絕的提交、回退點、下一個決策」。最終 SHA 於交班訊息列出。主控審核後才決定合併。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
