# GENESIS 分支、實驗與資料導航

## 12 月 28 日 · 依研究用途取件

[Dot 交班](https://github.com/Yojui-Zhang/GENESIS/blob/653864b/docs/DOT_ES912_HANDOFF_20261228.md) · [生命原型邊界](https://github.com/Yojui-Zhang/GENESIS/blob/1b0e3c3/docs/I1_LIFE_PROTOTYPE_ENTRY.md)。以下為 origin/dot 研究提交，使用 git show SHA 查閱。保留原分支及反例，主線只納入[獨立回讀](../research/i1_life_read/README.md)。

| 用途 | 提交與限制 |
|---|---|
| 學到關聯及重啟 | E101 b365fbd、E102 114784c。可作對照，指定目標未證自主形成 |
| 身體、參與及控制歸還 | E112 44018d0、E118 cdca66a、E119 b9f5602。保留初敗與恢復，非真人驗收 |
| 需求與共同機制 | E120 9f67784、E121 39c4a7e。簡則可平手。E122 b055517 保留 T3 負例 |
| 重查、拒絕、共同世界 | E123 2911d73、E124 060e084、E125 792997c、E126 5af75ca。[離線檢視](https://github.com/Yojui-Zhang/GENESIS/blob/904e6a6/research/rd01/common_life_inspection/e126_evidence.html) |
| 暫停未執行 | [E127 d51c6a7](https://github.com/Yojui-Zhang/GENESIS/blob/d51c6a7/research/rd01/born_participation/PAUSE_HANDOFF.md) 不作結果 |

## 歷史快照

2026-12-24 公開快照。起點為 main 58a110b，當時 GitHub 共 34 支，另增列後續主控研究。分支名連到封版檔案樹，短碼連到協議、結果或收件紀錄。以提交為準，勿直接在歷史分支續寫。33 支研究分支尖端當時均不在 main 的祖先鏈中。採納結論、挑選部分檔案、合併整支是三件不同的事。

<a id="i1-transfer"></a>

**I1 雙向交接**　[共用起點與分工](../HANDOFF.md#i1) · [主控裁決](../PROJECT_PLAN.md)。下列提交均已進公開 main，請按 SHA 追溯，無須另併分支。下一題主動求知尚未執行。

| 原研究支與結果提交 | 資料與重現 | 限界 |
|---|---|---|
| console/i1-stream-cost · b38f0f5 | [串流成本](../research/i1_stream_cost/README.md) | 48 筆，前綴類型混淆 |
| console/i1-cache-feedback · 32ff0f3 | [快取回條](../research/i1_cache_feedback/README.md) | 96 筆，切換首次不可知 |
| console/i1-unseen-operation · 71d7717 | [數值遷移](../research/i1_unseen_operation/README.md) | 60 筆教學與 1128 筆凍結預測，未驗主動選題 |

<a id="dot03"></a>

**主控接回**　[當期排程](../PROJECT_PLAN.md) · [交接](../HANDOFF.md#dot) · [P1 交易裁決](I1_AUTHORITY.md)。dot/i1-evidence-03 自 a19db8c 到 12a5693，4bd2543 合併[研究原件](../research/i1_evidence_03/README.md)。[收件裁決](../RESEARCH_HISTORY.md#dot03)未准入資料或放行實驗。以下各支排程為當時紀錄。

## 主線、早期實驗與歷史收件

| 分支與固定版本 | 程式、試驗或資料位置 | 證據與採納界線 |
|---|---|---|
| [`main`](https://github.com/Yojui-Zhang/GENESIS/tree/58a110b0cd30045d81e264227e8d95c1e9f18bb2) · [58a110b](https://github.com/Yojui-Zhang/GENESIS/blob/58a110b0cd30045d81e264227e8d95c1e9f18bb2/PROJECT_PLAN.md) | [程式](../native/) · [離線訓練](../genesis_lite/) · [配置](../configs/) · [測試](../tests/) | AL-1.4 方案 I。主線進度只依已核結果 |
| [`dot/research-rollup-20261223`](https://github.com/Yojui-Zhang/GENESIS/tree/717c131f9bed3f58eea670c3859270f51fd8963a) · [717c131](https://github.com/Yojui-Zhang/GENESIS/blob/717c131f9bed3f58eea670c3859270f51fd8963a/docs/R14/RETURN.md) | docs/R14、R15、R16 及同版 configs、tests | 歷史彙整。R14 負例退步，R15、R16 不重計 |
| [`dot/cognition-first-20261223`](https://github.com/Yojui-Zhang/GENESIS/tree/f0e518c60e6fc7e378b972f820d671cc0d6659e7) · [f0e518c](https://github.com/Yojui-Zhang/GENESIS/blob/f0e518c60e6fc7e378b972f820d671cc0d6659e7/docs/R15/DECISION.md) | docs/R15、configs/r15_* | A0–A2 限定證據。A3 未放行 |
| [`r16/native`](https://github.com/Yojui-Zhang/GENESIS/tree/88ea780c276fae36d14fd0189813eb1fa4a197b7) · [88ea780](https://github.com/Yojui-Zhang/GENESIS/blob/88ea780c276fae36d14fd0189813eb1fa4a197b7/docs/R16/N/RETURN.md) | docs/R16/N 原生試件與 binding.tsv | N 執行端，與 Q、I 同題 |
| [`r16/oracle`](https://github.com/Yojui-Zhang/GENESIS/tree/c0d587312f78c793401a3885f010ae26b9b7c45c) · [c0d5873](https://github.com/Yojui-Zhang/GENESIS/blob/c0d587312f78c793401a3885f010ae26b9b7c45c/docs/R16/Q/RETURN.md) | docs/R16/Q 證明、案例與 Python | Q 參考，非新增樣本 |
| [`r16/integration`](https://github.com/Yojui-Zhang/GENESIS/tree/7770fcabd2a02a06d05e5247b40db9886237559c) · [7770fca](https://github.com/Yojui-Zhang/GENESIS/blob/7770fcabd2a02a06d05e5247b40db9886237559c/docs/R16/I/RETURN.md) | docs/R16/I 重播、閘門與表格 | I 整合。模擬綁定不證實感測 |
| [`dot/r16-control-20261223`](https://github.com/Yojui-Zhang/GENESIS/tree/21a760782c1b0b8bc2d2797f73efc08a96251856) · [21a7607](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R16/CONTROL_REVIEW.md) | docs/R16–R18、部署收據 | 依 [R16 終審](R16/FINAL_REVIEW.md) 判定 |
| [`dot/r18-g2-d-20261223`](https://github.com/Yojui-Zhang/GENESIS/tree/67b405bdeec40368fce3b66c03506060849555ec) · [67b405b](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/docs/R18/D/STATIC_RETURN.md) | docs/R18/D、scripts/r18d | R18-D 停於 P01 前，粗面 A/C 未測 |
| [`dot/i1-first-mind`](https://github.com/Yojui-Zhang/GENESIS/tree/87a959db24014b1d8c3824930cd9634ce737d6e7) · [87a959d](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/docs/HANDOFF_PAUSE_20261224.md) | docs/I1_*、configs、native、tests | M05–K01 原件。限 [主控收件](../RESEARCH_HISTORY.md) |
| [`dot/i1-evidence`](https://github.com/Yojui-Zhang/GENESIS/tree/287037baa0a84a286c5c09a779128df4da5e5ab9) · [287037b](https://github.com/Yojui-Zhang/GENESIS/blob/287037baa0a84a286c5c09a779128df4da5e5ab9/docs/I1_NATIVE_CONTACT_RETURN.md) | native/world、tests、docs/I1_*CUSTODY.json | 接觸與私有派送基準，非授權或學習 |

更早已整入或封存的工作按問題回查。主線的 [G2 WP-C](G2_LINK_AUDIT.md)、[B41](G2_DENSITY.md)、[E+D](G2_SECTIONS.md)、[Studio](STUDIO.md)、[世界核心](WORLD_REVIEW.md)、[Phase 1](PHASE1.md) 至 [Phase 4](PHASE4.md)、[M01](I1_M01.md) 至 [M04](I1_M04.md) 保留原恢復點。早期移出主線的逐筆資料依 [封存取回方式](../RESEARCH_HISTORY.md) 找回。模型與大資料依 [訓練入口](../TRAINING.md) 及 [來源](SOURCES.md) 核准，Git 樹不保證包含可用權重。

<a id="dot02"></a>

## 2026-12-25 · Dot 02 合併與主控裁決

eeea2c0 之後本輪 24 個遠端研究支尖端歸入以下兩支，保留歷史與未啟用 patch。d023049 當時僅採納決策、分工與索引。舊支不刪，不將合併樹用作實驗凍版。

| 研究合併點 | 採納範圍及尚缺證據 |
|---|---|
| [控制與環境 e3cde39](https://github.com/Yojui-Zhang/GENESIS/tree/e3cde3920fc146302beca0fc60766f0b2584a841/research) | C02、S01、DIR01、CLOSE01、SUP01、兩條 VM 診斷、工作流程及環境交接。DIR01 只驗空目錄。SUP01 四個翻譯單元語法通過，三項來源 SHA-256 與收據相符，未驗執行期。VM01 停止，VM02 局部隔離成功但降權退出 127。ENV-AC02 缺外部輸出硬界與管理條件。 |
| [研究證據 6d4867e](https://github.com/Yojui-Zhang/GENESIS/tree/6d4867eaec29e2bc806fb7fbdab70f25fa0a1c31/research) | I1 目標查詢 GQ01 合成 8 臂中確定正確 6、未知 2。RC01 依賴已知截斷規律，CS01 保留次序反例，CSE01 僅有限整數域。計畫回饋、OpenMCT、EMPS 均未提供合格因果來源。I2 的事件別名、快照來源、記憶入口及 I3 的目標失效、成本截點只保留隔離證據，未套用正式修補。 |

**主控後續採納 · Python 離線時間線**　從 d023049 獨立核對 EA-I2-01、KP-I2-01。[73f63ed](https://github.com/Yojui-Zhang/GENESIS/commit/73f63ed) 採納事件隔離，另修直接讀取 patch 及匯出 backend_options 的共享引用。初測三例失敗，修後連同無快照記憶重播 8/8 通過。沿用 v8 data() 格式及既有事件摘要，內部改存 JSON，取用有解碼成本。[07bfb6f](https://github.com/Yojui-Zhang/GENESIS/commit/07bfb6f) 修正跨分支替換第 0 拍快照再重算摘要仍被接受的反例。安裝前用既有重播核對，修前 8/9、修後 9/9。單 CPU 每次限 90 秒，重現用 bash scripts/test.sh tests/test_v8.py -k 'event_ or timeline_replay or no_full_edit or backend_options or tick_zero'。只驗記憶體內歷史完整性，非零拍快照來源、SQLite、原生運行與學習增益未驗，I1、I2 門檻不變。

**主控後續採納 · MB01 筆數上限**　[Dot 反例](https://github.com/Yojui-Zhang/GENESIS/tree/e52a29c/research/i2_memory_ingress) → [c46ffb2](https://github.com/Yojui-Zhang/GENESIS/commit/c46ffb2)。Python 離線 AgentState 改在欄位賦值前驗記憶筆數，避免 after 驗證報錯後留下超限值。JSON 仍為字串陣列，原有合法輸入沿用。超限舊資料明確拒絕，不自動截斷。Python 直接存取改為 tuple，單筆加入請用 agent.remember(text)，正常事件滿額淘汰最舊一筆。這只限制筆數，不限制字串大小，也不涵蓋跳過驗證的 model_construct 或 model_copy(update=...)。

基準 2f5a909 四個新增案例均失敗。修後單 CPU、每次 90 秒上限，tests/test_v8.py 選取 event_、timeline_replay、no_full_edit、backend_options、tick_zero、agent_memory、emotion_agent 共 14/14。tests/test_context_ownership.py 的 test_personal_window_survives_rejected_shrink 使用 7 筆 UTF-8 事件、容量 4、第二個體標記及兩個無代理物件，拒絕縮容並重載後仍一致。另通過 test_formal_source_scope_is_local。聯合篩選另含 test_event_dag_replay_and_logical_bytes，使用 pytest 暫存 SQLite 日誌，與 SUP01 無關。未開既有世界、未跑正式 R5F 或 A–C，不推論學習效益。

**非零拍記憶來源**　[主控 f84721e](https://github.com/Yojui-Zhang/GENESIS/commit/f84721e) 延伸 KP-I2-01。7b2e07c 會接受第 5 拍把已淘汰記憶填回、重算摘要、保持第 6 拍原樣的匯入。修後依時間先後從初態、事件及已驗快照重播，僅保存推導值。Runtime 在內建 ArticulatedPhysics 及 MuJoCo 用獨立驗證實例，拒絕時原接觸清單及世界不變。直接呼叫 Timeline.load 時請傳專用後端，自訂後端的副作用未保證隔離。

單次匯入所有分支和游標共用本機 Settings.max_ticks 求解步數，兩分支各 5 步時上限 9 拒絕、10 通過。歷史過長須由可信操作者調整本機預算，不能用輸入快照跳過查驗。這不限制檔案大小、RAM 或牆鐘。重現用 bash scripts/test.sh tests/test_v8.py -k 'event_ or timeline_replay or no_full_edit or backend_options or tick_zero or agent_memory or emotion_agent or replay_limit or positive_frame'。單 CPU、每次限 90 秒，18/18 通過。只證相同配置下的離線一致性，無法認證整份初態與事件被一起替換，未測跨版本、SQLite 或正式 I1。

**策略覆核**　[Dot 續研判斷](https://github.com/Yojui-Zhang/GENESIS/blob/8c2fff5/research/i1_resume_audit/README.md)與本輪 Gemini AGY 去識別摘要反審均支持停止共享機修補。採用先確認來源價值、暫不新建隔離基建的建議。否決 Gemini 提出的先跑 A–C 再建硬界，因為先決條件不能事後補，且管理交易無法量測學習增益。來源審查與既有環境證據核對可並行，正式作用與學習仍依[主線](../PROJECT_PLAN.md)依次審查。

## 主控 P0 → P1，按祖先順序讀取

| 分支與固定版本 | 程式、試驗或資料位置 | 證據與採納界線 |
|---|---|---|
| [`console/i1-projection`](https://github.com/Yojui-Zhang/GENESIS/tree/d9e6f14a695d8d4672667f725821cad73ca240fa) · [d9e6f14](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14a695d8d4672667f725821cad73ca240fa/docs/I1_PROJECTION.md) | [committed_projection.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14a695d8d4672667f725821cad73ca240fa/native/world/committed_projection.hpp)、[private_observation_broker.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14a695d8d4672667f725821cad73ca240fa/native/world/private_observation_broker.hpp)、[projection_compat.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14a695d8d4672667f725821cad73ca240fa/tests/projection_compat.cpp)、[projection_compat.py](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14a695d8d4672667f725821cad73ca240fa/tests/projection_compat.py)、[projection_compat.sh](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14a695d8d4672667f725821cad73ca240fa/tests/projection_compat.sh) | P0 提交後投影。24 列、5 幀，保留失敗案例 |
| [`console/i1-intent-wire`](https://github.com/Yojui-Zhang/GENESIS/tree/e5602070783ce6f0634b1e6f3bebac9380cf9ceb) · [e560207](https://github.com/Yojui-Zhang/GENESIS/blob/e5602070783ce6f0634b1e6f3bebac9380cf9ceb/docs/I1_INTENT_WIRE.md) | [intent_wire.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/e5602070783ce6f0634b1e6f3bebac9380cf9ceb/native/world/intent_wire.hpp)、[private_observation_broker.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/e5602070783ce6f0634b1e6f3bebac9380cf9ceb/native/world/private_observation_broker.hpp)、[i1_intent_wire.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/e5602070783ce6f0634b1e6f3bebac9380cf9ceb/tests/i1_intent_wire.cpp) | 終止式協議，僅歷史負控與基準 |
| [`console/i1-live-round`](https://github.com/Yojui-Zhang/GENESIS/tree/3120237d328f631864c5ea480f20857d3f3b7bb3) · [3120237](https://github.com/Yojui-Zhang/GENESIS/blob/3120237d328f631864c5ea480f20857d3f3b7bb3/docs/I1_LIVE_ROUND.md) | [intent_wire.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/3120237d328f631864c5ea480f20857d3f3b7bb3/native/world/intent_wire.hpp)、[check_live_rounds.py](https://github.com/Yojui-Zhang/GENESIS/blob/3120237d328f631864c5ea480f20857d3f3b7bb3/tests/check_live_rounds.py)、[i1_intent_wire.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/3120237d328f631864c5ea480f20857d3f3b7bb3/tests/i1_intent_wire.cpp) | 同程序 3／60 輪。固定回覆 |
| [`console/i1-request-review`](https://github.com/Yojui-Zhang/GENESIS/tree/d2fe44148ea4359585112aff9e8e94abfee942d7) · [d2fe441](https://github.com/Yojui-Zhang/GENESIS/blob/d2fe44148ea4359585112aff9e8e94abfee942d7/docs/I1_REQUEST_REVIEW.md) | [i1_request_review.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/d2fe44148ea4359585112aff9e8e94abfee942d7/tests/i1_request_review.cpp) | v1 末尾換行反例，原試件預期退出 1 |
| [`console/i1-request-scope`](https://github.com/Yojui-Zhang/GENESIS/tree/f2f3c94f8650be2df4b5058f39ec69d5dc9158c5) · [f2f3c94](https://github.com/Yojui-Zhang/GENESIS/blob/f2f3c94f8650be2df4b5058f39ec69d5dc9158c5/docs/I1_REQUEST_SCOPE.md) | [request_scope.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/f2f3c94f8650be2df4b5058f39ec69d5dc9158c5/native/world/request_scope.hpp)、[i1_request_scope.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/f2f3c94f8650be2df4b5058f39ec69d5dc9158c5/tests/i1_request_scope.cpp) | 請求互拒和額度判別，非庫相容 |
| [`console/i1-instance-scope`](https://github.com/Yojui-Zhang/GENESIS/tree/e5de3b0e168da95aaa9ad7c6d8975b37a191c711) · [e5de3b0](https://github.com/Yojui-Zhang/GENESIS/blob/e5de3b0e168da95aaa9ad7c6d8975b37a191c711/docs/I1_INSTANCE_SCOPE.md) | [instance_scope.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/e5de3b0e168da95aaa9ad7c6d8975b37a191c711/native/world/instance_scope.hpp)、[i1_instance_scope.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/e5de3b0e168da95aaa9ad7c6d8975b37a191c711/tests/i1_instance_scope.cpp) | 同配置重建分離。完整複製仍不可辨 |
| [`console/i1-reconcile`](https://github.com/Yojui-Zhang/GENESIS/tree/d230029b33fb4cf82aa9ed032eefd0723a254bbd) · [d230029](https://github.com/Yojui-Zhang/GENESIS/blob/d230029b33fb4cf82aa9ed032eefd0723a254bbd/docs/I1_RECONCILE.md) | [reconcile.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/d230029b33fb4cf82aa9ed032eefd0723a254bbd/native/world/reconcile.hpp)、[i1_reconcile.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/d230029b33fb4cf82aa9ed032eefd0723a254bbd/tests/i1_reconcile.cpp) | 14 項記憶體查詢，不授權重送 |
| [`console/i1-live-inquiry`](https://github.com/Yojui-Zhang/GENESIS/tree/7d59c7b24c9d21ae4efaf4cc21e6235ac70337cc) · [7d59c7b](https://github.com/Yojui-Zhang/GENESIS/blob/7d59c7b24c9d21ae4efaf4cc21e6235ac70337cc/docs/I1_LIVE_INQUIRY.md) | [intent_wire.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/7d59c7b24c9d21ae4efaf4cc21e6235ac70337cc/native/world/intent_wire.hpp)、[check_live_rounds.py](https://github.com/Yojui-Zhang/GENESIS/blob/7d59c7b24c9d21ae4efaf4cc21e6235ac70337cc/tests/check_live_rounds.py)、[i1_intent_wire.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/7d59c7b24c9d21ae4efaf4cc21e6235ac70337cc/tests/i1_intent_wire.cpp) | 單一 Probe 到查詢。收據、頭及來源仍為替身 |
| [`console/i1-row-path`](https://github.com/Yojui-Zhang/GENESIS/tree/712e4584df990bafc8f4f7413909407c9efdf0c8) · [712e458](https://github.com/Yojui-Zhang/GENESIS/blob/712e4584df990bafc8f4f7413909407c9efdf0c8/docs/I1_ROW_PATH.md) | [axial_contact.hpp](https://github.com/Yojui-Zhang/GENESIS/blob/712e4584df990bafc8f4f7413909407c9efdf0c8/native/world/axial_contact.hpp)、[i1_row_path.cpp](https://github.com/Yojui-Zhang/GENESIS/blob/712e4584df990bafc8f4f7413909407c9efdf0c8/tests/i1_row_path.cpp) | v1 共用列建構，四根八列。未開庫 |

每列只列相對前一尖端的程式與測試變更，首列對 287037b。協議、重現命令與本機結果指紋見各列短碼。後代已有祖先歷史，不再逐支合併。歷史通訊腳本依該次提交解讀。

## v1 准入前審查 · 已收件

- [dot/i1-v1-admission-01](https://github.com/Yojui-Zhang/GENESIS/tree/857cfdad89a0faa0a67cbf05e31c64ad39ad94db) · [Dot 857cfda](https://github.com/Yojui-Zhang/GENESIS/blob/857cfdad89a0faa0a67cbf05e31c64ad39ad94db/docs/I1_V1_ADMISSION_RETURN.md)。從 cca0cac 提交兩份未啟用差異及型別測件，原件在 research/i1_v1_admission。A–F 未執行。
- [console/i1-v1-owner](https://github.com/Yojui-Zhang/GENESIS/tree/56c3b91898b2c0397cc16a8de9886369d7366088) · [主控 56c3b91](https://github.com/Yojui-Zhang/GENESIS/blob/56c3b91898b2c0397cc16a8de9886369d7366088/docs/I1_V1_OWNER.md)。從 712e458 選取 World 所有權與讀取邊界，排除 Broker，新增 tests/i1_v1_owner_compile.cpp。僅語法通過，[准入暫緩](I1_AUTHORITY.md#p1-v1-准入裁決)。

## Dot 並行研究，按因果問題與依賴歸類

| 分支與固定版本 | 程式、試驗或資料位置 | 證據與採納界線 |
|---|---|---|
| [`dot/i1-review-index-01`](https://github.com/Yojui-Zhang/GENESIS/tree/f8068ac6bf024050fa9d3cc67c905bcc08aaec0e) · [f8068ac](https://github.com/Yojui-Zhang/GENESIS/blob/f8068ac6bf024050fa9d3cc67c905bcc08aaec0e/research/i1_review_index/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/f8068ac6bf024050fa9d3cc67c905bcc08aaec0e/research/i1_review_index) 僅文件 | 收件索引。15 支分支、19 項研究，不作樣本數 |
| [`dot/i1-private-history-01`](https://github.com/Yojui-Zhang/GENESIS/tree/38e9bdcc84f79f9fc62dd8ac71fbf458a395b249) · [38e9bdc](https://github.com/Yojui-Zhang/GENESIS/blob/38e9bdcc84f79f9fc62dd8ac71fbf458a395b249/research/i1_private_history/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/38e9bdcc84f79f9fc62dd8ac71fbf458a395b249/research/i1_private_history) H01_RESULTS.json、H02_RESULTS.json、h01.py、h02.py | H01/H02 可辨性與記憶下界。合成前史 |
| [`dot/i1-private-history-transfer-01`](https://github.com/Yojui-Zhang/GENESIS/tree/4c70a8f4c28bc3f48503076f4ac3b7ceb525940b) · [4c70a8f](https://github.com/Yojui-Zhang/GENESIS/blob/4c70a8f4c28bc3f48503076f4ac3b7ceb525940b/research/i1_private_history_transfer/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/4c70a8f4c28bc3f48503076f4ac3b7ceb525940b/research/i1_private_history_transfer) T01.json、check.py、risk.py | T01/T02 時機與遷移。共同先驗有限制 |
| [`dot/i1-private-history-critic-01`](https://github.com/Yojui-Zhang/GENESIS/tree/3d538e95684f3e8217a68bd92fa362ee9ab45341) · [3d538e9](https://github.com/Yojui-Zhang/GENESIS/blob/3d538e95684f3e8217a68bd92fa362ee9ab45341/research/i1_private_history_critic/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/3d538e95684f3e8217a68bd92fa362ee9ab45341/research/i1_private_history_critic) C1.txt、C2.txt、dependence.py、study.py | C1/C2 讀取成本與相關噪聲。需校準 |
| [`dot/i1-policy-evaluation-01`](https://github.com/Yojui-Zhang/GENESIS/tree/512ca9614a4b639696bd3679b7158cf81f7f50de) · [512ca96](https://github.com/Yojui-Zhang/GENESIS/blob/512ca9614a4b639696bd3679b7158cf81f7f50de/research/i1_policy_evaluation/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/512ca9614a4b639696bd3679b7158cf81f7f50de/research/i1_policy_evaluation) PE1.txt、PE2.txt、pe1.py、pe2.py | PE1/PE2 缺測收益界。不可只報已標樣本 |
| [`dot/i1-self-model-01`](https://github.com/Yojui-Zhang/GENESIS/tree/f152c156ce8c2255c0d1fb2f4fa224186311afde) · [f152c15](https://github.com/Yojui-Zhang/GENESIS/blob/f152c156ce8c2255c0d1fb2f4fa224186311afde/research/i1_self_model/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/f152c156ce8c2255c0d1fb2f4fa224186311afde/research/i1_self_model) SM01_RESULTS.json、sm01.py | SM01 以原發版本計分 |
| [`dot/i1-versioned-residual-01`](https://github.com/Yojui-Zhang/GENESIS/tree/6ae027896e529a1bb8cdb598b9418b19eabbfdba) · [6ae0278](https://github.com/Yojui-Zhang/GENESIS/blob/6ae027896e529a1bb8cdb598b9418b19eabbfdba/research/i1_versioned_residual/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/6ae027896e529a1bb8cdb598b9418b19eabbfdba/research/i1_versioned_residual) VR01_NATIVE.tsv、VR01_RESULTS.json、check_vr01.py、vr01.cpp | VR01 ← SM。不同父版須分流，冷啟可能退步 |
| [`dot/i1-version-cut-atomicity-01`](https://github.com/Yojui-Zhang/GENESIS/tree/a70149d4736498a8c1974d0124d9aa13e768c69e) · [a70149d](https://github.com/Yojui-Zhang/GENESIS/blob/a70149d4736498a8c1974d0124d9aa13e768c69e/research/i1_version_cut_atomicity/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/a70149d4736498a8c1974d0124d9aa13e768c69e/research/i1_version_cut_atomicity) VC01.txt、check.cpp | VC01 ← SM。雙體部分成功不等於共同提交 |
| [`dot/i1-versioned-residual-guard-01`](https://github.com/Yojui-Zhang/GENESIS/tree/91a397c3c7917a45193f8794f3172ff1f118b42e) · [91a397c](https://github.com/Yojui-Zhang/GENESIS/blob/91a397c3c7917a45193f8794f3172ff1f118b42e/research/i1_versioned_residual_guard/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/91a397c3c7917a45193f8794f3172ff1f118b42e/research/i1_versioned_residual_guard) VG01_NATIVE.txt、vg01.cpp | VG01 ← VR，參考 VC。有限暫存保護 |
| [`dot/i1-equivalent-version-tag-01`](https://github.com/Yojui-Zhang/GENESIS/tree/5a850f7279a58acc9e6a073e7ef78c9a56b7cf73) · [5a850f7](https://github.com/Yojui-Zhang/GENESIS/blob/5a850f7279a58acc9e6a073e7ef78c9a56b7cf73/research/i1_equivalent_version_tag/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/5a850f7279a58acc9e6a073e7ef78c9a56b7cf73/research/i1_equivalent_version_tag) ET01_NATIVE.txt、et01.cpp | ET01 ← VG。只允已證等價的別名 |
| [`dot/i1-query-consensus-01`](https://github.com/Yojui-Zhang/GENESIS/tree/9686e8aeaa9eb740f5509a076e1958905b6c8260) · [9686e8a](https://github.com/Yojui-Zhang/GENESIS/blob/9686e8aeaa9eb740f5509a076e1958905b6c8260/research/i1_query_consensus/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/9686e8aeaa9eb740f5509a076e1958905b6c8260/research/i1_query_consensus) QC01.txt、check.cpp | QC01 已知族局部共識，域外有錯 |
| [`dot/i1-bounded-query-value-01`](https://github.com/Yojui-Zhang/GENESIS/tree/ac29670ed551c30da11a69c7244d60e19cbeaf71) · [ac29670](https://github.com/Yojui-Zhang/GENESIS/blob/ac29670ed551c30da11a69c7244d60e19cbeaf71/research/i1_bounded_query_value/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/ac29670ed551c30da11a69c7244d60e19cbeaf71/research/i1_bounded_query_value) BV01.txt、check.cpp | BV01 有界查詢受逐出成本影響 |
| [`dot/i1-local-recheck-budget-01`](https://github.com/Yojui-Zhang/GENESIS/tree/7936392ac2827c25581441e47bbd2c7c60262173) · [7936392](https://github.com/Yojui-Zhang/GENESIS/blob/7936392ac2827c25581441e47bbd2c7c60262173/research/i1_local_recheck_budget/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/7936392ac2827c25581441e47bbd2c7c60262173/research/i1_local_recheck_budget) LB01_NATIVE.txt、lb01.cpp | LB01 分開已付與已收，33 B 超標 |
| [`dot/i1-local-recheck-compact-01`](https://github.com/Yojui-Zhang/GENESIS/tree/6f1adf376165e403c5ef40b9e734a4c8bff9cc54) · [6f1adf3](https://github.com/Yojui-Zhang/GENESIS/blob/6f1adf376165e403c5ef40b9e734a4c8bff9cc54/research/i1_local_recheck_compact/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/6f1adf376165e403c5ef40b9e734a4c8bff9cc54/research/i1_local_recheck_compact) LC01_NATIVE.txt、lc01.cpp | LC01 ← LB。32 B 候選，未證淨效益 |
| [`dot/i1-source-admission-01`](https://github.com/Yojui-Zhang/GENESIS/tree/c4f89ecad214e14a81ad45a0bf6d48b911c3be38) · [c4f89ec](https://github.com/Yojui-Zhang/GENESIS/blob/c4f89ecad214e14a81ad45a0bf6d48b911c3be38/research/i1_source_admission/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/c4f89ecad214e14a81ad45a0bf6d48b911c3be38/research/i1_source_admission) 僅文件 | SRC-N01 外部來源未准入 |
| [`dot/i1-source-actuation-02`](https://github.com/Yojui-Zhang/GENESIS/tree/faf5dba290b989dbe6b538266fd5f2d9a784e375) · [faf5dba](https://github.com/Yojui-Zhang/GENESIS/blob/faf5dba290b989dbe6b538266fd5f2d9a784e375/research/i1_source_actuation/README.md) | [同版目錄](https://github.com/Yojui-Zhang/GENESIS/tree/faf5dba290b989dbe6b538266fd5f2d9a784e375/research/i1_source_actuation) 僅文件 | SRC-A02 參考 N01。無資料放行 |

Dot 各列只列該題目錄，所有程式、紀錄與輸入均依各自 README 解讀。主控抽查重跑過 H01、PE2，其他依封版說明分類，見 [採納限制](../RESEARCH_HISTORY.md#i1-dot-return)。本次僅核對索引，不重跑實驗。

## 缺口、順序與停止條件

| 優先 | 需要回答的問題 | 能改變下一步的結果 |
|---|---|---|
| Dot 03 封存 | 能否證明早期本人訊息與獨立結果可用？ | 0/3 准入，僅新增合法根級資料或另准採集才重審。見[恢復條件](../HANDOFF.md#dot) |
| 主控 HOLD | 唯一交易候選能否在合規環境驗證？ | SUP01 凍版 f470d18 僅語法證據，ENV-AC02 缺完整外部輸出硬界及管理條件。無新證據不重試 |
| 審查後 | 權限、消耗與結果能否同列提交？ | 僅經放行才開新根隔離試驗。競爭最多一列、撤權或確認回滾零新作用、遺失回覆不重送、唯讀重播一致。未過不執行 J2 |
| 因果驗證 | 個體自己的觀測會改變行動嗎？ | 經科學與技術覆核後另凍結 J2。比較作用、不作用、遮蔽與同史負控，核算外功及耗散。固定提案只算通訊或物理證據 |
| I1 學習 | 同當前、不同合法私史能改善選擇嗎？ | 現在只有一筆本人讀數。先要真實較早派送與獨立結果。比較清空、固定、同資訊解析與在線方法，保留未觀測分母、成本、退步及跨根表現。收益界跨門檻即未知 |
| 後續 | 長時成本、遷移與視覺品質 | 依 [計畫](../PROJECT_PLAN.md) 推進 I1 M→C→R、I2–I5。G2 體積差 7.294% 仍超 5%，A3 與 R18-D 仍停。不得用展示或合成成績抵銷門檻 |

**維護方式**　只在分支交回、基準改變或正式裁決時補一列或更新位置。結果與命令留原件，來源理由留 SOURCES，排程只改 PROJECT_PLAN。公用工作樹可能留有其他分支的輸出，歸屬以原報告、輸入配置與日誌摘要核對，不從當前分支名稱猜測。
