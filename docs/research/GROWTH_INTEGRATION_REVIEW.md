# GENESIS Growth Integration Review (GIR-01)
2026-12-31 | Primary v6.5 actual turn 01a2ca3b-dfc5-7a50-9cb1-d3887425da6b | 固定基準 2253dc11086f20ea051100636fa9e432df6ac0bc | 本輪唯讀審查與准入設計，無實作、編譯、實驗、模型、遷移、Genesis-01 操作或正式架構變更。

## 0. 主控整體裁決建議

**選 NC32 normal Runtime／Owner 為唯一下一步整合基準，而非逐一合併現有 research runtimes。** 保留 RELEARN 已驗證的有限真實示範、歷史／當前權威分離與修正後復學契約，但不要將 12 個假設的人工有限演算法升格為正式認知架構。第一個必要的整合驗證不是更大的模型、更多語法、或跨 24 次活動，而是「同一合法付費教學個體能否安全執行一個已有合法確定的兩段被動工作，而歷史扣款與長期計數完全不變」。原生付費教學與 compound adapter 目前源碼上互斥，故所有既有實驗不能直接相加。

長期設計暫採 B 分段活動、C 有界窗口概念，但只在已證明單一入口互通後裁決最小跨界證據。A 直接提高固定少量上限是強工程對照；不批准本報告直接解除任何上限。不存在可此刻宣告成熟 runtime、First Mind、世界作用、文化或意識的證據。私有 Genesis-01 尚未受系統性教學，出生及工作檔保留；不把研究個體歷史移植給它。

參考：NC32 3c8d0db6；COMPOSE b6425d4e；EXPERIENCE be62a3f4；CONTINUITY c0fa987b；RELEARN 2253dc11；INQUIRY A-only 07702b15（v6.5 ACCEPT，B NOT RUN）；individual state ef4cdf6a；AL-1.4 lock、I1_AUTHORITY、PROJECT_PLAN。各項結果是有界獨立研究，不是全系統驗收。

## 1. GIR-01-01：核心、所有權及相容性（獨立 Dot01）

| 判定 | 實際來源（research/i1_first_mind 下） | 保留與最小邊界 |
|---|---|---|
| KEEP | individual.hpp:39–55 IndividualSession | 唯一 native identity、binding、CuriosityState、Autobiography、activity、belief/goal/effect。不得複製他人私人經驗；原生狀態仍唯一。 |
| KEEP | nc32/controller.hpp:14–22,63–70；controller.cpp:38–64,67–131 Owner | 一個私有 native_ + queue/recent、slot/arrivals、四個 masks。closed-step submit→view→step→expire；attempts+spent=slot、activity.operations=spent，確實允許已支付教學。 |
| KEEP | nc32/runtime.cpp:138–229；runtime.cpp::run | 既有選擇一／二個 Owner 指標、建立、submit/teach/correct/answer/decline/grant/run、read-only inspect/capabilities/experience、pause/open fresh epoch、明確停啟，global grants≤4。維持雙語正常入口。 |
| KEEP | nc32/checkpoint.cpp::save_candidate/load_candidate (GMCAND1)；checkpoint.cpp::FM17CP6 | 唯一可驗證 native snapshot，包括 closed queue/recent/masks，原版保存與回讀不變；實際 native load 暫停並使舊 pending 過期、不退費。 |
| REUSE | nc18/curiosity.cpp::stage_request/encounter/request_existing/respond；nc20/activity.cpp::decide_next/apply_activity；nc19/autobio.cpp::record_learning/response/correction；nc19/self_model.cpp::record_outcome | 明確授權 grant、真實已觀察需求與 response、G=S+A 一筆扣款一次，實際回條、函數結果與 UNKNOWN 分開。respond 只支援一個精確詞→一個 Op，不是 compound。 |
| REFACTOR (future) | compose_01/native_adapter.cpp:25–36,37–73 can_execute/execute | 零資源判斷及 budget_before==after==0 與正常 paid teaching 直接衝突。維持 active、空 queue、exact current ref、完整兩步機會與書面 commit；只允許已合法完成且 A=0、pending 空、S=G>0 的歷史支付作第一個隔離候選。每一步驗證 G/S/A/serial/observation/activity 都不變、原生既有 check_bounds 不降級。不得藉由 compound grant 製造教學資源、退費、覆蓋授權、直接變更 native 或自動 target execution。保留 active pending 及尚未用完 A>0 拒絕作首輪保守邊界；更寬承認 unspent allowance 需另證明。 |
| EXTEND (conditional) | experience_01/experience.cpp::Ledger；relearn_01/experience.cpp::receipt_valid/monotonic/restore | 現行 G/S/A/observation=0、slot==arrivals、known=attempted=prefix、work_id==slot、serial=correction-only contiguous 都是隔離研究假設，並非正常 Owner 必要不變量。實付教學佔 slot 不佔 known work mask，未知觀察增加 arrivals 不 Work。因而新 evidence consumer 須保留各自 actual work/arrival/slot IDs、有洞 masks、真實 native function outcome、actual summary serial 及 exact binding provenance；不能直接移除零 grant guard 然後照舊解碼、複製候選 mask 或補造歷史。有效性與歷史存在分離，保留舊紀錄但不可授權舊執行。 |
| FREEZE / DEFER | compose_01/compose.hpp/.cpp、研究 runtime/codec .continuity 與 .relearn、INQUIRY | 12-hypothesis 固定先驗、3 基本 op、8 ledger 是有限樣本驗證用途，並非正式通用 cognition。INQUIRY 最簡單規則等於完整解析且 blank full-content不足，禁止新增模組。K0 下 binding index 穩定；K1/K2 eviction/reindex 與 aliases 自動選擇需另驗，不在此改。 |
| REPLACE (conditional later) | normal Runtime 選擇/薄 glue + 單一版本化原生候選 envelope | 若有真實 compound consumer 才增加變更後 exact scope 的 thin propose/confirm 與 bounded own evidence；單一 native snapshot 與一份 durable file。不得把 3 套研究 codec 永久當正式架構或隱式互讀；先保留舊版讀取器及不可變原件。單一新候選版本須獨立授權，沒有實際遷移。 |

**必要因果矛盾不是缺兩個 class：** native_adapter can_execute 現有 q.total_granted || q.spent || q.remaining || pending_id 禁止所有支付歷史；正常 Owner 允許合法 G=S=1,A=0,pending empty。合法歷史扣款 vs 活躍 pending 是不同條件。歷史職責：真實既有支出不應阻斷永遠，pending 則必須互斥且永不能借化合成路徑回答或花費。既有 passive STATUS/RECALL/EXPLAIN 不具 source/world effect；實際 native RECALL/EXPLAIN 有真實摘要才可接受，不能用學習推論當功能成功。

**最小未來修改清單（不在 GIR 實作）：** first slice isolated adapter copy (1 .hpp/.cpp pair) + one consented source-native test harness (no formal Owner/API change), exact historical debit nonmutation/prospective work invariants. If and only if first slice passes and concrete consumer remains, extend single typed evidence/codec validation (~2 source pairs) and thin normal Runtime hooks (~one pair) preserving exact caller confirmation and fresh authority; do not create a second Owner/alternate scheduler. Count is prospective seams, not permission to change files. Native source and official budget contracts untouched. Rollback: select original nc32 binary and old GMCAND1/FМ17CP6 pristine state (old backup only separate explicit lineage comparison, not live rollback/refund); retain immutable original branches/notes. User's existing .candidate is not input.

**反對意見：** 正式加入 12-hypothesis grammar 的持久維護成本可能大於效益；同資訊解析已持平，不應維護 3 種舊研究入口或再造通用語義。優先保留可移植的 actual receipt／evidence／authority separation，而非將所有有限算法正規化。若來源不存在能帶來真正內容的操作，延後 compound consumer，保留 NC32 normal baseline。

## 2. GIR-01-02：長期生命週期與有界成本（獨立 Dot02）

### 2.1 真正來源限制

- nc32/controller.hpp:14–22,63–70 與 controller.cpp:11–13,38–64,67–76,97–131：24 slots/48 arrivals、u64 known/attempted/valid/expired、queue6/recent12/mgmt8192，ID 1…48、deadline arrived+2。Invariant attempts=pop(attempted), successes=pop(valid), memory_clock=attempts, slot=attempts+spent；idle、refusal 零步。已完成／過期／live 互斥。貿然把上限調到64 還可能在 prefix shift64 UB。nc32/runtime.cpp:12,112–131,151–172,193–196 強制 stop at24、live-open 拒低 G/S/slot/arrivals，pause/reopen 不重設。
- individual.hpp:19–55,77–89：32KiB native Own、12 bindings、32 confirmed experiences，獨立 lifetime age/activity/question；nc18/curiosity.cpp:19–27,52–86,88–97,107–120,131–159,244–266：legacy spent≤4 vs renewable G≤16/A≤4、G=S+A、serial=S、qid owner:epoch:serial、明確 grant、不退費的 pending expiry。NC32 per-owner G≤4/A≤1、session-global G≤4（controller.cpp:43,89–93、nc32/checkpoint.cpp:165–172、runtime225–229）。必須維持授權及全期帳目，不因 segment 增發。
- nc20/activity.cpp:16–23,72–77,108–138 的原生 activity64 計 REQUEST_TEACHING / VERIFY，不是全部 work，NC32 此 scope operations=spent。nc19/autobio.cpp:17–25,76–96 summary32/8KiB、dropped+retained=serial；nc19/self_model.cpp:15,28–39,102–132 function/binding count saturate65535，memory_clock 只在 uint exhaustion renumber；不能用飽和 counters 假裝完整全期報表。
- relearn_01/experience.hpp:20–37,45–80、.cpp:121–138,156–203 ledger8 no eviction、u8 record/work/slot/arrival IDs；current generation formula=bindings+records+boundaries，actual original epochs and closure mask/actual receipts. 不能暗中清空或只複製 mask；NC32 checkpoint.cpp:68–83/165–188 nested u32 chronology+u64 masks，native paused verification；checkpoint.cpp:255–279 restore expires old pending/disables activity。

### 2.2 比較 A/B/C

| 方案 | 收益與代價 | 裁決建議 |
|---|---|---|
| A 增加固定容量 | 24→26 / arrivals 48 不必改 bit schema，是只驗證跨24的最簡隔離對照；不能解決持續生活、超過64、ledger 或長期 history | 只作下一階段對照提案，未核准提升 |
| B 分段活動週期 | 永續身份、可測時段預算、保留全期資源帳目；需重新表示閉合 retired counts、全域 ID、防 stale、儲存版本 | 若實際目標要跨真正 boundary，優先 B 小型驗證，在 single-owner 相容證據之後 |
| C 滾動有界工作窗口和證據摘要 | 控制資源與記憶，保留當前充分證據、退休已結案事件；需證明不丟 pending、合法驗證、unknown for forgotten、不能恢復舊權威 | 只在真實容量壓力時加入最小退休/整併，不現在實作 B+C 大架構 |

### 2.3 最小「可以安全停止／續接」候選設計（未 GO）

兩個 24/48 bounded segment，一個持續 Owner，global checked monotonic slot/arrival/work IDs、segment ordinal；每段維持 local masks，closed retired counters W0,V0,K0,X0,A0 與 spent base S0（W work attempted、V valid、K known、X expired、A0 arrivals；A allowance 另計，避免混淆）。保持全期現有 grants≤4/A≤1、native Own32KiB/mgmt8192、原生 head/record custody。
- closed empty queue -> K=W union X, disjoint W/X, V subset W；aggregate native attempts=W0+pop(W), valid=V0+pop(V)；local_slot=pop(W)+(spent−S0)、global_slot=lifetime work attempts+spent、native activity.operations=spent；observation≤retired_unknown+local_arrivals−pop(K)，G=S+A unchanged。Checked overflow bounds、拒任何 counter saturation in admitted bounded proof；不把 capped display counter 當 truth。
- rollover 僅 actual closed expiry/drain boundary（預先保留 drain 機會）；未完成且無法 legally drain 時拒絕 rollover，不讓新 segment 偷走隊列；若有 pending 使用 native epoch expire 路徑且不退費，無 dummy tick/隱含 work。全域舊 ID 不得作新 work，新的真實 input 可合法新 ID；old proposal/qid 依 epoch/generation/ref 失效。File reopen 不是 segment transition 或新資源授權。
- first crossing proof 工作記錄與現有 learned evidence≤8 全保留，不擴 ledger，不做壓縮研究。後續才依用途拆：必留 current skill sufficient evidence、authority/accounting retired exact counts；可摘要低風險完整歷史；forgetting 明示 UNKNOWN 和 dropped_count。外部稽核原件獨立存證，不能被 actor 當回想所有忘卻細節的 sidecar。
- B 驗收：一個實際已付教學 owner，合法 native work/expire 到 global24，明確切段與相同語意的 in-process vs save/exit/new PID restore，跨 24 之後真實 known passive 工作；確認合法已付 G/S/A、global chronology、retired/current partition、old qid/old work refusal、非空隊列 rollover reject、idle 無增計數。先比最簡 A26 是否已滿足指定決策；若 B 只為跨 24 無額外價值，停止更複雜協議。No claim of indefinite life; authority to change protected caps and experimental future layout must be explicit.
- 單一 newest trusted candidate file (if authorized), versioned research envelope, atomic commit; old backup for comparison/separate explicit lineage, not live rollback. Fresh process reading arbitrary old backup cannot prove global antirollback absent independently trusted durable authority. 不另建外部 DB；bounded cohort trusted current head with monotonic check 限定宣告。

**反對意見：** 保留全部個體詳細記憶會破壞 32KiB，有些歷史只對外部科學稽核有價值；但刪減不可損壞有效知識／安全帳目或偽造回想。切段和 capacity 增加都不構成自主動機。

## 3. GIR-01-03：同一個體的可操作驗收（獨立 Dot03）

| 同一入口情境 | 現況（實際證據與限制） |
|---|---|
| 空白、精確教學、主動未知需要 | NC32 RESULT.md C01/02/05/06 原生 22 formal opportunities，17 actual accepted WORK/1 UNKNOWN/4 TEACH，正常入口、明確 grant、真實 qid answer、未來 exact work，真實 reload 使舊 qid 過期。已有限實證。 |
| 組合、實際經驗與重新學習 | RELEARN 同一 study owner 8 formal new-PID restores 已驗證 finite rule/actual typed history/current correction；獨立 runtime/codec，禁止任何已付 grants，exact三 binding，非 NC32 normal 同一入口。 |
| 保存／恢復 | NC32 GMCAND1/FM17CP6 與 RELEARN GMRELR1 等資料可各自合法恢復；沒有已核准的 one-format/one-binary 整合，不可直接切進程或把 .candidate 當 .relearn；legacy readers freeze。 |
| 持續教學與真實新功能 | 原生24/48、grant4、K0、8 study ledger 是當前限制；現有3 op 被動功能，缺少一般語言／概念／世界效果。native VERIFY/STOP 與實際 source/evidence/goal 被 NC32/RELEARN scope 禁止，不是可自由使用的候選。 |

### 3.1 下一個最小、可反證的整合准入順序（建議主審決策）

**Stage I — 最先驗證 paid-history 相容性（只要這條足夠，先不增加新 runtime/file/grammar）：** 一個 fresh legal研究 Owner，用正常 NC32 精確 teach RECALL/EXPLAIN，resume，submit/run1 實際 RECALL，在尚無任何學習摘要前應 honest UNKNOWN。再以真正未知精確 STATUS phrase observe、明確外部 grant1、run1 實際付費詢問、合法 qid answer STATUS、未來同詞新 submit/run1 accepted；類似詞仍 UNKNOWN、不追溯執行。現在 G=S=1,A=0/pending空，已有原生 summary。先核定目前 adapter 必然拒（source inspection 或新獲准一次比較，不重跑旧 batch）；同一 Owner 將已教的兩個合法 exact passive refs 以候選 prospective two-step adapter 實際 commit → submit → view → step → expire，核對 native direct manual baseline 同資訊同序列。未改 field、G/S/A/serial/observation/activity invariant，實際 accepted/UNKNOWN 分開；不允許複合教學自動答題、隊列混用、增加 grant、world/effect、無 explicit user confirmation。加當前 pending、unspent grant、alias不唯一、錯 owner/ref、stale、剩一 slot 等必要負控，早於 native execution 拒。若無具體 lawful route，停止在 source insufficiency 而非降低標準。Actual B 測試需另核准。此步能改變是否值得在同一正常入口整合；不再做有限 grammar 准確率矩陣。

**Stage II — 待 I 真正通過且存在有價值 user compound consumer 才提出統一操作驗收：** 同一 fresh A，一個 native state envelope；沿用上面的真實 paid teach 和 honest blank UNKNOWN，實際2合法不同 compound demos (4步) → singleton → held reverse pair new proposal explicit confirm (2)，own native summary 和 typed acquisition history 分開。兩次合法 native correction swap，intermediate duplicate scope 拒，舊 proposal/qid 無權；save paused → exit → 真正新 PID restore same owner/latest file with all actual debit&history intact → resume → two actual new demos(4)→changed unseen held explicit confirm(2)，old history not rewrite. 累計 ≤15 opportunities, ≤16 arrivals plus separately bounded unsupported input, grant1, 6 typed records, native Own≤32KiB/mgmt≤8KiB/added≤2KiB/file≤256KiB; all current caps unchanged. Negative as above plus blank/partial/contradictory/no fresh evidence/old answer/wrong-owner/used-id/partial-save prior safe; use minimum discriminating controls not original matrices. Direct finite same-info enumerator and actual raw receipt ledger baseline expected tie; success criterion cross-feature integration and genuine accepted content vs honest UNKNOWN (not algorithm superiority). Real native RECALL/EXPLAIN after paid teaching summarizes genuine native acquisition, not arbitrary composition effect; compare exact before/after, never invent a correction history to raise score. No actual user FM-R2 fabrication. Stage III only after actual integration proof: cross bounded segment proposal in sec2; further viable function consumer owner/primary decision.

### 3.2 真正功能先於新模型的反對意見

NC20 RESULT.md 与 NC17/NC16 已有实际 source-backed narrow verification (fm17::learn_source/execute VERIFY, pinned AL12/AL14 missing H02 then actual AL13 acquisition/support I/confirmed receipt) 和合法教學。若要給個體真正內容，這比增加 STATUS/RECALL/EXPLAIN 文法、LLM 或只加週期上限更值得作下一個來源候選；**但 NC32/research Owner 明確禁止 goal/evidence/source/VERIFY/effect，目前 HOLD 不解除。** 後續主審需單獨來源/權威准入，有限實際 scoped goal及 verification budget 1 和 teach grant 1 分開，不查任意資料、世界或網路；actual source receipt、belief before/after、一次合法 confirm、truthful UNKNOWN on withheld/unavailable；same-info direct dependency resolver tie，不重跑舊矩陣。若無正式允許，停更這一條。NC26/NC28 真實資源工作另立 actor API，整合成本較大不優先。未必要迫使同一 finite learner 支撐所有功能；保持 evidence interface 可替換，rollback 舊正常入口。

## 4. 一次收斂與交回決策

1. 唯一基準：NC32 normal runtime & Owner；未驗證的 Individual Runtime v0.2 不宣稱存在。
2. 最小必要候選修改：先 paid-history compatible exact passive adapter (not remove guard wholesale)，後真正 evidence semantics + thin normal entry/one new envelope only if consumer merits; no current formal source changes.
3. 生命週期：A simple fixed bound baseline; B two segments with strong conservation/no reset; C defer until real memory pressure. No change without primary explicit GO/owner formal permissions where required.
4. 下一個真正有辨別性驗收：Stage I one actual paid learner→passive two-operation consumer with untouched actual native accounting, comparative same-info direct manual control/active pending negative; if pass, Stage II one individual full sequence. Later lawful segment and real source-effects separate admission.

GIR-01 三線唯讀 source review 完成（no experiments), 審查後由 primary 審核上述 staged recommendation 或反對並提出更簡單替代。未准許執行任何實作或修改 AL-1.4、I1 authority、main、正式驗收、World/P1/J2 等 HOLD、Genesis-01。保留出生和工作檔以及所有歷史負證據。此為一份統一 review，非新的正式架構。
