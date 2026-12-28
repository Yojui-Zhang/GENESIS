# GENESIS 交接｜Dot 研發處與主控台

## 2026-12-29 · Dot 當期接班入口

**[Dot 工作單與 I1 → I2 驗收路線](docs/DOT_I1_I2.md)** 已備妥，發起人轉交即接班。以 origin/main 的工作單為準。D0–D6 可連續執行，X1/X2 依證據接續，毋須等主控逐件審核。本班只做離線開發。舊派工、分支名稱與次數限制不沿用，原封存與正式權限限制保留。

**2026-12-29 主控**　[巡行回饋](research/i1_motion/README.md) 工程收件，預測不升級。施力前時序已核對，2400 子步簡單阻力估計勝出。[等額感測](research/i1_sensing/README.md) 平均改善但 9 組正常側超限，停止變體。[E123](research/i1_life_read/README.md) 僅一次成對分歧。分支審查結案，E108 快照不相容。[F1](research/i1_cut/README.md) 僅人工保存點資料層通過。F2 環境及人工前綴預檢通過，36/36 前綴反例拒絕。跨程序人工資料交付通過，兩種錯配均拒絕。下一步待裁決 W 單根同動作續行，未准活會話。勿重跑原件或自行開啟分歧試驗。已備妥交接，尚未確認 Dot 開工。

**2026-12-28 更新**　主控接回。先看[本期順序](PROJECT_PLAN.md)與[分支證據](docs/BRANCH_MAP.md)。Dot 未連線，未派工。E126 僅收診斷及反例，E127 尚未執行。E120、E121 同當前配對無異史，雙鍵直接拼接可被換鍵解釋。E121 按鍵方向及 E126 側查均可由短史重現。遮蔽早期經驗改變兩個提案，但簡則仍重現 14/14。E96 僅收事前不可辨負控，缺可重複的修正正例。此族結案，按計畫收件條件再開。不重跑一次性試驗。以下保留前班程序，不自動啟動。

## 12 月 25 日交接快照

**主控在位，雙方交接已備妥，尚未派工。** [共用起點](#i1) · [Dot 研發處](#rd) · [主控台](#control) · [舊案限制](#dot)。 先讀 [AGENTS](AGENTS.md)、[當期主線](PROJECT_PLAN.md)、[分支、實驗與資料索引](docs/BRANCH_MAP.md) · [主控收件](RESEARCH_HISTORY.md#i1-evidence)。[AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md) 不變。前一班的派工與分支建立步驟已失效。

<a id="i1"></a>

## 共用起點 · I1 有限記憶與主動求知

2026-12-25，最近研究提交 `71d7717`。本頁管交班，[PROJECT_PLAN](PROJECT_PLAN.md) 管順序，原始方法、程式、逐筆 CSV 及重現命令均在下列實驗目錄。先讀裁決，不以重跑當接手。**目前只證明特定任務的歷史資訊價值，個體能否主動選到有用經驗仍未知。**

| 證據 | 可沿用 | 不可外推或再調參 |
|---|---|---|
| [串流 b38f0f5](research/i1_stream_cost/README.md) | 24 對中保留早期節省量 MAE 48.54，清空 66.71 | 未低於共同預測事後下界 22.92，方向全對可由前綴類型解釋 |
| [快取 32ff0f3](research/i1_cache_feedback/README.md) | 64 筆可分歧位置，最近一票／累積票／已知規則成本 8／19／4 | 同史切換首筆不可預知。無雜訊，不能推論越新越可信 |
| [未見輸入 71d7717](research/i1_unseen_operation/README.md) | 六模式各 10 筆教學、188 筆凍結預測。左右同意 852 對、0 錯、276 未知 | 最近鄰 1106 對、18 錯、4 未知。原成本 138 對 20，解析 2，不升級。±50 是事後找出的答案，不能當新試題或提示 |

三案皆為本機離線診斷。正確、錯誤、未知分列。未知半錯只作已約定比較，不是正式能力或安全門檻。不要把同一機制的多列當獨立根。先查 [QC01 局部共識與族外反例](https://github.com/Yojui-Zhang/GENESIS/tree/9686e8a/research/i1_query_consensus)、[歷史查詢對照](https://github.com/Yojui-Zhang/GENESIS/tree/6d4867e/research/i1_goal_query_value) 和 [有界查詢](https://github.com/Yojui-Zhang/GENESIS/tree/ac29670/research/i1_bounded_query_value)，避免重做已知規則下的合成選題。

### 兩邊都先做

1. 先確認發起人通知的當班角色，交班前的提交者記下遠端 SHA、未完成項及已用預算。主控尚未交棒時 Dot 不自動開跑。交接不重置試驗次數。
2. 從公開倉庫執行下列唯讀核對。若基準不在主線、已有同題支線或工作樹有未提交內容，先查差異及未交回產物。保留原樹，不覆寫、不強推。
3. 確認無撞題後，按角色從當時 origin/main 開新 worktree，例如 `git worktree add --no-track -b dot/i1-query-01 ../GENESIS-dot-i1-query-01 origin/main`。主控用 console/ 前綴及不同路徑。分支或目錄存在時先核對進度，不以換名重跑。不要推本機限定歷史。

```bash
git fetch origin
git status --short --branch
git worktree list
git branch -a --list '*i1-query-*'  # 舊 query-consensus-01 只供對照
git merge-base --is-ancestor 71d7717 origin/main && git log -1 --oneline origin/main
git diff --stat 71d7717..origin/main -- PROJECT_PLAN.md HANDOFF.md research/
```

<a id="rd"></a>

## Dot 研發處 · 12 月 25 日歷史派工（已由本頁首段取代）

**唯一問題**　同樣的起始資訊、預測器與查詢費用，個體自己選擇下一筆觀測，能否比固定或隨機選擇更有效地修正未查項目的判斷？

- **先篩題。** 選一個不同於舊三案的離線機制。至少兩段合法歷史要導向不同的有用查詢，排除永遠問同一鍵的捷徑。另設合法查詢用盡仍無法區分的同史異果對。若只有看裁判答案才知道該問什麼，或查詢本身改變評分目標而無法同條件比較，停在設計反例，不寫大框架。
- **先凍結再執行。** 在專屬 research 目錄先提交假說、版本、來源許可、機制切分、教學／查詢／評分集合、費用與停損，再單獨提交程式。建議首輪每臂一筆等價額外查詢，拒絕、失敗、無回覆均計費。無查詢只作零成本參考。固定策略只依開發資料選定，隨機用事前固定種子或確切枚舉。加同資訊強解析對照，額外規則或真值上界另列。不得在查詢前讀取未選回覆、模式名、分支順序或評分答案。保留私史更新前後的預測與每一步成本。
- **判定。** 同一評分集合核算每根 (錯誤＋0.5×未知)/總數，另報覆蓋、最差根、查詢成本與負例。候選須嚴格勝固定、隨機與無查詢，最差根不劣於最佳固定基準，同史不可辨對均保留未知。未勝同資訊解析只保留選題價值，不主張方法優勢。持出、正式升級另審。
- **自主續作。** 通知接班後，符合上述條件可先做一個隔離開發對照。若有增益，自行預登一個不同機制的遷移反證；若無增益，只在能區分「選題錯」與「收到後不會用」時做一次同資料歸因。若前提不成立，可改做另一個有實質差異的設計反例。毋須等逐筆審查，最多一主一續，記錄負例後交回。不得重抽種子、按答案改門檻或變相重開舊題。
- **資源。** 建議每案單 CPU，編譯及執行共 90 秒、暫存 8 MiB，開始前確認可行並鎖定。C++17 讀取器、Python 離線評測，優先標準庫。測試用專案環境，ROS 外掛衝突時以 `env -u PYTHONPATH PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 限本次程序。無依賴或超預算就留真錯誤與未測項，不改共享主機、借 GPU 或換第二主機。此預算與權限不能套用到封存的 A–C。

<a id="control"></a>

## 主控台 · 持有主線與收回裁決

當班自行研發時沿用上列同一問題與標準。Dot 已領題時，不重跑其試驗，僅處理獨立反證或收件。收到「Dot 已交回」先 fetch、比對實際 base 和 HEAD，沒有新增提交則核對本機未提交內容，不重算舊功。

1. 在獨立工作樹以 `git log --oneline BASE..HEAD`、`git diff --stat BASE...HEAD` 和 `git diff --check BASE...HEAD` 確認預登早於實作與結果，檢查使用授權、資料可公開性及回退點。BASE 換成實際提交。
2. 由逐列收據獨立重算分母、成本、未知、各根差與最差根。檢查選題早於回覆、同史分叉收到相同輸入、評分不回流；特別挑戰固定題號、模式標籤或不同費用能否解釋提升。缺收據即未知。只執行許可的工程回歸，不重跑一次性試驗。
3. 分開裁決「保留反例／採用工程對照／值得下一個研究／正式升級」。有用的負結果可以單獨收件。僅主控決定合併及更新 main，核對遠端 SHA 並同步本頁與計畫。可疑來源或混入私有歷史則隔離原支，只取核准的公開部分。

### 雙向交班回條

在當班研究目錄的 README 末段填寫即可，不另建平行進度表。開工用第一行，交回補齊其餘。

```text
當班角色 → 接手角色｜分支、工作樹識別、BASE、唯一問題、預算
預登 SHA｜程式 SHA｜結果檔摘要或未執行原因｜遠端 HEAD（提交後回報）
輸入版本、切分、種子、命令、環境｜原始結果路徑｜已耗時間與空間
逐臂正確／錯誤／未知、最差根、成本、反例｜失敗、跳過、未測分列
建議採納與反對理由｜禁止重跑項｜剩餘預算、待決事項、下一步、回退 SHA
```

## 舊案與權限邊界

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
