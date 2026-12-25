# RS-A01 · 私有風險支持度與查證決策的語意接點

**事前預登（未執行、無候選程式／新資料）。** 2026-12-25，主控＋三 Dot；`dot/i1-risk-support-readout-01` 自最新正式 main `fcbde6610abfccebcaf9d721c39286f4e956f990` 建獨立 worktree，復原備份 `dot/backup-i1-20261225-1600` 同 SHA。不以先前跨情境來源未准入為有理由改門或補考；[VT-A01 結案](https://github.com/Yojui-Zhang/GENESIS/tree/14eb720a2fb4406a24dc9af9981eab54c41f0db6/research/i1_volatility_source_admission) 已 STOP。本案是真實 GENESIS 離線程式接點的工程語意門，不測新模型或提高分數。**唯一決策**：C14 風險 readout 已將未有／已過期本地支持的風險先驗 fallback 與有資料估計都回傳數字，C15 直接讀數字決定查證。能否用既有有界狀態、無新學習或資訊，保留「本窗有估計依據／只有 prior」與候選決策依據，而不把未知誤稱低風險或擅自查證？若實際消費端不需要這項語意，不建議正式採納。

## 已有程式／限制（非新實驗）

- [self_assess.py](../../genesis_lite/world/self_assess.py) L5–30：實際 `ErrorForecast.receive` 把收到的 `replies != -1` 按一致、衝突 group 聚合為 n 與 bad 的四個 batch window；若無相應支持，`forecast()` 回傳 .05 fallback（不是量測到 .05 的當前錯率），否則依既有 .95 檢查可靠度假設去噪並 clip；pooled 分開用 n、bad 的總和。
- [study_self_assess.py](../../scripts/study_self_assess.py) L17–33：實際 C14 兩 batch 延遲消費 `forecast` 的 grouped/pooled，保存的是數字曲線；[study_subgoals.py](../../scripts/study_subgoals.py) L35–41、58–65：C15 接收這些數字，呼叫 [subgoals.py](../../genesis_lite/world/subgoals.py) L5–29 `choose`，選有利且超過價格的組，平手先選較早 group。既有 C15 analytic 比較使用固定 [-.05,1.]，價格 .10、.50。本案**原函式、舊 fitting、actions 與價格均不改**，不執行訓練或重跑歷史。
- [test_self_assess.py](../../tests/test_self_assess.py) L8–22 已證 missing／expiry 數字回退；L25–54 已驗兩 batch delay／無未來洩漏及 invalid feedback。之前 [C14 R4Q](../../docs/R4Q.md)、[C15 R4R](../../docs/R4R.md)、[C9–C15 REVIEW](../../docs/C9_C15_REVIEW.md) 已拒對相同雙來源反轉堆疊策略，偏選反證下實際錯率與預報可能不一致、一次性查證不建立目標生成或閉環。此案**只看終端 consumer 語意**，不把重現 expiry 或低數值誤報為新結果。與 [BP01](https://github.com/Yojui-Zhang/GENESIS/tree/3c45a3412e9dd8efbc17787be065cdc98e186e4b/research/i1_bounded_provenance) 及 [belief design](https://github.com/Yojui-Zhang/GENESIS/tree/0244a0eb94d13d349aa8057f09e9f72a7f903385/research/i1_belief_consolidation) 的「依據不是數字強度、遺忘不能宣稱現有證據」概念相容，不重試其 counterexample。

## 固定 fixture 與同資訊對照

使用原始已提交 `ErrorForecast` 和 `choose`（不改 formal/source）。最小研究 readout 純讀既有 `_window` 聚合 n、bad 與實際 `forecast()`，不儲存新歷史、不向 evaluator 取答案、不增加學習資料、不得改任何風險數字或舊 action。這只是對原本類別內尚未輸出的 support 額外標註，而非新增可觀測資訊；正式 caller 是否應使用新契約未驗。

每批 400 個合法 bool choices 全 True，group 前200 False（一致）、後200 True（衝突）；對每一組固定實收 n∈{0,1,200}，實收 bad 個 reply=0，其餘收到的=1，其他 reply=-1。組內 bad 固定從前開始，無隨機、未來 truth 或策略挑樣；所有 fixture 均為**工程輸入**而非真人或實際物理收據。每個 fixture 新建立原類別，按下表唯一固定 sequence feed；只驗整體最後的 readout／consumer，而非再跑逐步 expiry test。

| fixture | sequence (group0 n/bad ; group1 n/bad) | 終端 n、bad | 預期原始風險、pooled |
|---|---|---|---|
| F fresh-low | 一批 200/19 ; 200/19 | 200/19 ; 200/19 | ≈(.05,.05), .05 皆 supported |
| E expired-high | 一批 200/190 ; 200/190，接四批 0/0 ; 0/0 | 0/0 ; 0/0 | (.05,.05), .05 皆 prior-only |
| N never | 0 批 | 0/0 ; 0/0 | (.05,.05), .05 皆 prior-only |
| M0 mixed-high | 一批 200/100 ; 0/0 | 200/100 ; 0/0 | (.5,.05), .5 支持只在0 |
| M1 mirrored | 一批 0/0 ; 200/100 | 0/0 ; 200/100 | (.05,.5), .5 支持只在1 |
| ML mixed-low | 一批 200/19 ; 0/0 | 200/19 ; 0/0 | ≈(.05,.05), .05 支持只在0 |
| S sparse | 一批 1/0 ; 0/0 | 1/0 ; 0/0 | (0,.05), 0 只有1筆支持、不證可靠／校準 |
| B both-high | 一批 200/154 ; 200/100 | 200/154 ; 200/100 | (.8,.5), .65 皆 supported |
| T supported-tie | 一批 200/100 ; 200/100 | 200/100 ; 200/100 | (.5,.5), .5 皆 supported |

共9 fixtures、12 個 receive batches／4,800 個 legal reply slots，2,201 已收、2,599 missing；終端窗口內合計 n=1,801。None、missing、expiry 不能當成 agreement。每 fixture 2 個固定 C15 價格、18 個 consumer readouts；工程分母非獨立統計樣本。所有數值、count、legacy action、typed reason、是否全組支持及平手均記錄。F 與 E/N 的 .05 接近（浮點可能相差一 ULP），只以絕對誤差≤1e-12 比較 numerical projection，並核實際 action 相同；不要求 bit-identical 或硬將浮點量當 provenance。

三個對照共享同一模型、相同 inputs/price、預報與 update：

1. **Legacy** 用實際 `forecast` group 並呼叫實際 C15 `choose`（固定 coefficient[-.05,1.]、price .10/.50；不呼叫完整 C15 train/evaluate），保留實際 group／pooled／action，無額外介入。
2. **Typed readout** 對每組及 pooled 分別回報 n、bad、原數字、basis：n>0 `RECEIPT_PRESENT_CONDITIONAL`（在舊 checker/selection 假設下有當前本窗樣本，**不等於已校準／可靠／獨立或充分**）；n=0 `UNKNOWN_NO_CURRENT_SUPPORT`（原 .05 僅 numerical prior）。pooled 有樣本不表示各組有樣本。固定 gain=−.05+risk；原 `choose` action 保持為記錄、**不被 typed reason 改動或重新執行**。若有支持組的 gain>price，輸出 `PROVISIONAL_SUPPORTED_CANDIDATE`＋best supported group（同舊 strict > 及首索引 tie），明示全部組是否 supported、是否有多 supported winners；若有任何 unknown group，不能稱全組全域最佳或自動查證；若所有組 supported 且沒有 profitable estimate，`NO_PROFITABLE_SUPPORTED_ESTIMATE` 就是條件式數值判斷；若任何組 absent 且無支持組估計利得大於價格，`UNKNOWN_NO_CURRENT_SUPPORT`（不把原 SKIP 當充分理由），候選值 None；所有 typed output 皆無 query authorization。
3. **Strong same-information analytic** 只以同 legal batch receipts 掃最後四批，獨立計算每組及 pooled n,bad，exact rational r=clip((bad/n−1/20)/(9/10),0,1)，n=0 時 numerical prior 1/20 且 basis unknown；依相同 strict gain>price 及最早 tie 產生 legacy action/typed reason/candidate。這是同資訊強解析，不新增 priors、不讀候選內部資料，用它核每一個結果。預期與候選契約完全一致，不宣稱勝過解析。

事前 consumer 預期（按 .10/.50）：

| fixture | 原 action | typed reason |
|---|---|---|
| F | skip/skip | NO_PROFITABLE_SUPPORTED_ESTIMATE / 同 |
| E,N | skip/skip | UNKNOWN_NO_CURRENT_SUPPORT / 同 |
| M0,M1 | 0/1 respectively at .10；skip at .50 | PROVISIONAL_SUPPORTED_CANDIDATE，只 support 組、不稱 global best／UNKNOWN_NO_CURRENT_SUPPORT |
| ML,S | skip/skip | UNKNOWN_NO_CURRENT_SUPPORT / 同（S 的第0組為 RECEIPT_PRESENT_CONDITIONAL，n=1 亦不認證低風險） |
| B | 0/0 | PROVISIONAL_SUPPORTED_CANDIDATE，all groups supported／同 |
| T | 0/skip | PROVISIONAL_SUPPORTED_CANDIDATE，tie／NO_PROFITABLE_SUPPORTED_ESTIMATE |

**事前通過門（只工程）**：全部9/18 fixtures／consumer decisions 完整；legacy 實際數字與 analytic exact projection≤1e-12、legacy action與 analytic 逐項相同；candidate n/bad/basis/reason/candidate/tie/all-supported 與獨立 analytic 逐項相同；candidate readout 前後既有 window 及 `forecast()` 不變（無資料更新／改變原函式）。F 支持低風險 vs E/N 無當前支持同 legacy actions、ML/S 不誤把 pooled 支持分配到缺組，S 僅一筆樣本只報 receipt present、不得認證低風險，M0/M1 .10 顯示支持候選但與 unknown peer 不宣稱全域最佳、.50 無支持有利項仍 unknown，B/T 正控不變原 numeric semantics。全保留失敗／unknown／不符；任一失敗，停損，不改 fixture/threshold 或重跑求過。

## 資源、反審與界線

現有 Python 3.12.2、NumPy CPU，固定單 CPU/90s/8MiB scratch（含全部 receipts / stdout/stderr/resource logs，不等同 OS byte/heap quota）；固定極少量輸入與 output，無 git 主線 source patch、無新資料源／package、訓練、權限、DB、IPC、VM、J2。此預登先 push，另經主控／科學／技術評議後才能 freeze code，再由 main controller 明確核 exact freeze 僅一次執行。保留負控與全部 outputs。三 Dot 初評共同鎖定 C14→C15 真 caller：實作方提醒舊 expiry 已驗、近 .05 浮點不必 bit-identical；科學方以 no-evidence prior 與 support/readout 語意差為唯一效力，不能把它當獲益學習；技術方重視 group／pooled 分別及保持原 action；主控採用窄工程驗收，Gemini review 已實際獨立文字回覆退出0，見下方仍未執行的覆審。**有資料≠獨立／不偏選／新鮮版本或充分驗證**，舊 checker 可靠度、選擇機制及實際世界真因尚不確定；typed reason 不是主動探索規則、行動准許、校準、人格或 First Mind 進度。若沒有實際 consumer 依賴此語意、不需要額外呈現或保存，無正式升級理由。AL-1.4、I1／P1、所有 HOLD、main 與舊候選不改。

**事前 Gemini 反審與主控澄清（初版 `0331344ef7f93353cabb5b8740a9775ddf0355c1` 保留；未執行或取得任何新結果）。** Gemini 實際獨立文字審查退出0：若 caller 忽略 metadata，只是 cosmetic；n>0 不代表可校準／驗證低風險，稀疏、偏選 missingness、時間漂移／不對稱 checker 及即將離窗的最舊 batch 都可能失真；把 provisional 當策略會餓死 unknown 組。主控採更精確 `RECEIPT_PRESENT_CONDITIONAL`、保留 n/bad，加唯一 S（一組只有1筆收據且觀測 mismatch=0）作語意負控；**不是**新的 confidence／minimum-n threshold、CI 或策略，不湊新模型驗收。對無當窗支持的風險只有邏輯 [0,1] 未知範圍，非統計區間；數字 .05 仍依舊如實保留，所有原 actions 皆不改。不得由一筆或任意一組 n>0 宣稱經驗足夠／可靠，也不將反例藏在低 coverage；不新增 recency schema 或多層級信心。此案只驗 consumer readout 若不傳 basis 就不能從數字及原 action 證明 supported-vs-prior；若後續沒有實際 consumer 使用，不採納。

**事前 code freeze，仍未執行／import。** 原 `self_assess.py` SHA256 `910c0ac0a48c2f6ff25de6c0f89831771512b37d91d52110ba120f579e58ca91` 及 `subgoals.py` SHA256 `3faec66bd8d5f84aa92f0a94379a7148a0b1ecbc7e560675bc86ad2119441fe9` 封存（實際 import 路徑＋前後 SHA 核對）；原類別／原 choose、固定 prices 不改。候選只從既有 window snapshot 讀 n/bad 和 numeric forecast；同一 legal arrays 的獨立 Fraction oracle 從最後四批逐筆計算（不讀候選 window）。只有多個**有利且同 top** 的 supported 組才標 tie（T 的 .10 vs .50）；無候選無 tie。固定全部9/18 outcomes、完整 count 和 source/mutation/control gates，single attempt code、bounded result≤512KiB。launcher 新 private scratch、existing pinned Python -I -B、single CPU 86+2s 全 launcher hard deadline／≤90s 實測，per-file cap + bounded records、aggregate apparent/allocated 限8MiB，保留 rc/time/stdout/stderr/resource/完整結果或既得 failure。未經 exact freeze 獨立覆審與主控 one-shot GO 不執行 code、歷史 tests 或 train。

**仍未執行之 launcher 覆審修正。** 先前 code freeze `dad4fce8e4cdaa54aab920aaaf7ea3d1aa981ed1` 保留；明確用 apparent 或 allocated 任一超額即 exit1（避免 shell `set -e` 在 AND-list 中跳過首個失敗），已得任何失敗 receipts 仍保留。probe 本體、fixture、價格、gates、原始 source hashes 及單次上限完全不變；待 final exact freeze 放行。

## 唯一執行及結論 · 接點語意限定通過，尚不採納正式功能

主控與雙反方先於任何執行覆核最終封版 `245c7069d85dbc9df599ab26dbba7e13fbd5ee34`（probe SHA256 `e4e3c65b5a32710797cd4912426f07a7249c084528214bebbe31d3c2075ccc17`、launcher `e881041dfd58a2af1a1bd010e7d0abf115a0f85baea32960aff98c032ed2cc96`），僅一次實行。完整原始 [result.json](observed/result.json) 16,665B、SHA256 `969750fd797ea234f62b5e88c3241ddc749976277f5d1d3e00a08a916096009a` 先封存 `71741292f48e354e501025bdd9e618252f267ffb`。實際 9/9 fixtures、12 batches、4,800 固定 slots、2,201 received、2,599 missing、終端 current support n=1,801、18/18 consumer projections；4 aggregate gates、10 explicit controls、每 fixture 6 gates 均通過，無跳過／未發生的 fixture。原模組前後 SHA 及實際 import path 核對通過，原 window 與 forecast 不變。所有每組／pooled risk 同 exact Fraction oracle（最大絕對浮點差約1.11e−16，非 byte equality）；18 個原 action 與 exact analytic 相同，18 個 typed reason／candidate／tie 與 oracle 相同，沒有預報／策略勝過解析的證據。

| 固定案例 | 實際 legacy (.10/.50) | 實際 typed 消費端語意 |
|---|---|---|
| F（fresh，各組 n=200,bad=19） | skip/skip；group 與 pooled 0.049999999999999996 | 兩個 `NO_PROFITABLE_SUPPORTED_ESTIMATE`，只在舊值模型下的條件式判斷 |
| E（expired）、N（never） | 全 skip；group、pooled 0.05 | 四個 `UNKNOWN_NO_CURRENT_SUPPORT`；不是當窗估計過的低風險 |
| M0/M1（支持 .5、另一組 prior .05，pooled .5） | .10 選0/1 各一，.50 皆 skip | .10 兩個 `PROVISIONAL_SUPPORTED_CANDIDATE`，未知另一組，不得稱全域最佳；.50 兩個 UNKNOWN |
| ML、S（mixed low／sparse） | 全 skip；S 的 n=1,bad=0 numeric 0 | 四個 UNKNOWN；S 第0組 receipt-present conditional 仍不認證低風險、pooled 支持不能填另一組 |
| B（group .8/.5，pooled .65） | 0/0 | 兩個 provisional、all groups supported；不增加/改變實際 action |
| T（group .5/.5） | 0/skip | .10 一個 provisional supported tie（沿用 first）、.50 一個 no-profitable-supported，不誤報 tie |

全18原 action＝13 skip / 4 選0 / 1 選1；typed readout＝3 conditional no-profitable-supported / 10 UNKNOWN / 5 provisional，其中 M0/M1 .10 只在支持組說有候選，不能將未觀測對方當成低價值。F 與 E/N analytic risk 同 1/20、原兩個價格下 action 相同；浮點尾數一 ULP 不同，並非宣稱任何浮點 bit pattern 絕對不可辨識，受支持數字及 prior-only 數字必須具明確 basis 才能可靠傳遞語意。不是補做 expiry test；新增證據是固定 C14→C15 消費接點可用已保有 n/bad 資料、無新觀測而**明確標註適用性**，且不改原 numeric/action。S 的正收據特別反駁 n>0＝可靠／已校準。所有 query-authorized/global-optimality claim 均 false。以上為固定 synthetic engineering fixtures，不是18個獨立根、真實個體效果、實際查證／反事實／因果、First Mind 或任何正式 I1 品質驗收。

主控、科學反方及技術反方獨立逐項重算原始固定 counts、Fraction risk、actions/reasons/controls，均吻合（技術覆審另核 16,665B 原始 SHA、9/18、兩源 SHA、rc0、完整資源收據；結論僅為 narrow readout、不可自動採納）；未執行任何額外樣本、回歸、重跑、學習或替代策略。Gemini 反方事前提出「如果 consumer 忽略它只是 cosmetic」，此界線保留：這只是 readout 候選契約，尚無正式 caller 接受或利用它、沒有證據它會改善 actor 決策或抑制錯誤，所以不修改原版 `ErrorForecast/choose` 或正式架構。須有合法實際消費點及可影響決策的獨立效益／安全驗證才考慮採納，否則停在研究證據，不加抽象層、不重開 R4Q/R4R 固定雙來源面板。選擇性 missing、checker 可靠度假設、漂移、樣本相依、舊收據適用性／校準等仍**未知／未驗**。

full launcher [0.12s](launcher/full_time.txt)、inner [0.10s](launcher/time.txt)、RSS31,528KiB、[rc0](launcher/outer_rc.txt)；stdout/stderr 原件各0B。最終 filesystem apparent20,938B／allocated36,864B（[預留額度與測量](launcher/resources.json) SHA256 `bb6b82ce485e264a62ab152359a35f5419c83ffdc68732faf6c7f988020ccd96`），全過1CPU/90s/8MiB，無 GPU、網路或外部資料。未因剩餘預算追加驗證。AL-1.4、I1、P1、J2、DB、VM、所有 HOLD 與 main 不變。**RS-A01 工程診斷結案，不自動採納。**
