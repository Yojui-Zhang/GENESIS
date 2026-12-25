# GENESIS 歷史實驗與復原索引

當期工作只依 [PROJECT_PLAN](PROJECT_PLAN.md)。[分支、實驗與資料索引](docs/BRANCH_MAP.md) · [清理前完整索引](https://github.com/Yojui-Zhang/GENESIS/blob/01b9a78042f589e6f6c670e18693bbf95e049ae7/RESEARCH_HISTORY.md)保留歷次排程、種子、負例及恢復點。查研究依據見[來源與取捨](docs/SOURCES.md)。

| 問題 | 回查入口 |
|---|---|
| R16–18 採納及停止範圍 | [主控覆核](docs/R16/FINAL_REVIEW.md) · [A3 證據缺口](docs/A3_SOURCE_REVIEW.md) |
| R6–13 實際閉環與造型偏差 | [R6](docs/R6_LIVE_RESULTS.md) · [R12](docs/R12_SELECTIVE_RESULTS.md) · [R13 回退](docs/R13_REPAIR_RESULTS.md) |
| R0–5 重用、記憶與資源 | [重用](docs/REUSE.md) · [R4z](docs/R4Z_RESULTS.md) · [R5f](docs/R5F_RESULTS.md) |
| G2 E＋D、Demo、WP-C | [E2l–E5](docs/G2_SECTIONS.md) · [Studio](docs/STUDIO.md) · [B41 負例](docs/G2_DENSITY.md) · 原暫停點 `b76ac37` |
| v0.10 舊基準 | [品質報告](docs/QUALITY_v0.10.0.md) · [更早基線](BASELINE_AUDIT.md) |

## 只取需要的原件

清理前版本 `archive/pre-cleanup-01b9a78` 指向 `01b9a78042f589e6f6c670e18693bbf95e049ae7`。移出 docs/results_v0.10 全目錄及 results_reuse 下 R4p–x、R4z 與 R4y/z 工作站逐筆報告。R4y 本機報告仍供校準讀取。舊協議中的相對路徑以當時版本解讀。

```bash
git fetch origin tag archive/pre-cleanup-01b9a78
git diff --name-only --diff-filter=D archive/pre-cleanup-01b9a78 8a04641
git show archive/pre-cleanup-01b9a78:docs/results_reuse/r4p.json | less
```

## 按需查閱

- [開發流程與任務範例](CONTRIBUTING.md) · [建置與操作](README.md) · [訓練環境](TRAINING.md)
- [表面](docs/P0_SURFACE.md) · [深度](docs/P0_DEPTH.md) · [分層與文字](docs/P0_LAYERS_PROTOCOL.md) · [服裝資料](docs/GARMENT_DATA.md) · [穿模](docs/CONTACT.md) · [配件](docs/OUTFIT.md)
- [歷史規劃](https://github.com/Yojui-Zhang/GENESIS/blob/ffa68a4/PROJECT_PLAN.md) 與 [v0.9 基線](BASELINE_AUDIT.md) 供追溯。

## 2026-12-24 主控覆核 · Codex

公開主線 082cc9a → [Dot 交回 87a959d](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/docs/HANDOFF_PAUSE_20261224.md)，135 提交、227 檔。只有兩個既有文件改動，其餘是研究新增檔。整支留作不可變回查點，不併入主線：舊交班狀態衝突、凍結試件與大型逐筆資料沒有部署依賴。來源記錄見 [SOURCES](docs/SOURCES.md)。

| 範圍 | 採納與拒絕 |
|---|---|
| M05、M06、C01、R01 | 保留可辨與不可辨配對、撤回、喚醒成本、反思負控。中央同史無法分辨，簡單對照可勝或打平，不升策略 |
| L01–07 | 接受限定觀測適應與查證價值。L03 重播未完。L04–06 不證優於解析。L07 僅重用強對照數學，不採 NL |
| E01–03、O01–09、V01–02 | 保留跨程序私史、唯一提交、分支及受限承諾工程證據。O05 未進量測、O08 SKIP 合約失敗。V02 六條生命線 6/12 履約、10/18 價值，外授目標不證自發目標 |
| S01、G01、GP、K01 | S01 前置止、G01 50/54 執行、GP P3 7/21 人工執行且未讀真 NPY。K01 只證名義座標與歧義，不擴成 K02 |

**獨立核算範圍**　依 [14 臂順序](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/scripts/l07_tank_study.py#L29) 對[公開摘要](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/docs/I1_L07_RESULTS.json)各 run 的 metrics_ADC.all.mae 等權平均。8 個不同 run，239656 有標、5112 缺標。FA 1.034036、E18 0.894041、NL 0.955677 ADC，Passive 三 run 的 NL−E18 為 0.10011305，超過 0.1。核對原 predictor 與凍版 688cc32 相同。其餘為文件與程式抽查，未接觸原始持出、未驗私有收據、未重跑封存實驗。

**主控工程收件**　[DelayedResidual](native/world/delayed_residual.hpp) 抽取自 [E18](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/tests/i1_l07_predictor.cpp)。每個私有流各一實例，呼叫者須提供合法時序的 16 維有界特徵、正規化錨與固定父偏移。當拍讀數只修正兩拍前的預測，缺測即過期；兩種誤差平均與加權嶺迴歸只在有效回報時更新。未載入父權重、原始量測或凍結執行檔。不是部署或原始成績重現。

獨立人工測試 128 拍，以所有可用歷史逐拍批次最小平方重算，容許絕對差 1e−10，更新數須相同。另驗重複、跳步、非有限及越界輸入拒絕後可接續。物件靜態上限 4096 bytes，不計暫存、外部特徵及父模型。96 項相關測試通過。重現用 `OPENBLAS_NUM_THREADS=1 bash scripts/test.sh tests/test_delayed_residual.py tests/test_local_recheck.py tests/test_attribute_memory.py tests/test_bounded_votes.py tests/test_vote_budget.py tests/test_world_history_durability.py tests/test_cross_calibration.py`。回退只需撤回此元件提交，保留文獻與收件裁決。

**多速率回饋**　c761e7d 以兩拍前切點判定，採樣區間 [15,15] 可同時晚於切點 0、10，在 20、30 兩次報到竟更新兩次。現按單流、單預測跨度保存上次採用的採樣時間上界，僅嚴格晚於上界才再學。原例更新一次。時間界限重疊即使實為新樣本也會跳過，須另計覆蓋率。偽造或以記錄時間取代採樣時間仍無法識別。固定跨度直接預測需要各自的父預測，不能據此推論已學會多步行動選擇。

重現沿用上列七檔，99 項通過。種子 1224，1、2、10 拍各 128 步與批次解一致（絕對容差 1e−10），含缺測。另驗回報重複、重疊、倒序、同值新樣本及失敗後重試。下三角緊密儲存後，本機兩拍物件 3280 → 2072 bytes，十拍 3480 bytes，各實例分計，不含工作區。未使用真實資料或變更正式驗收。

**目標時間與到達時間**　ce82574 的十拍負例在切點 0 發出，100 收到 [1,1]、最晚可用 100，舊版學一次。現於發出時指定 [91,100]，該例更新零次。研究介面 TimedOrigin 必填同時基 Window，原切點 < first ≤ last。採樣區間須整段落在閉窗內；OutsideTarget 如缺測過期，不改權重。Result.prediction 是當拍新預測，scored_prediction 僅於 Applied 提供過去實際發出的預測，避免用已學到答案的權重回算成績。窗口寬度須事前依任務決定，仍須獨立證明時基及採樣界限。比較策略須同步報告涵蓋率及共同可評樣本，不能靠挑窗提升分數。

同七檔重現 99 項通過。另在時序測試內對 1、2、10 拍各 128 步，每三拍一次讓量測下界提早一單位越窗，逐拍預測、更新數與直接省去該回報的對照一致，原預測核對一致。兩拍物件 2104 bytes、十拍 3640 bytes，增加 16 bytes／待配對槽。不涉及真實資料及主評。回退此變更時同步撤回新版時序測試，保留舊版錯配負例。

## I1 evidence

Codex 接回 · a72a268 → [287037b](https://github.com/Yojui-Zhang/GENESIS/tree/287037baa0a84a286c5c09a779128df4da5e5ab9) 共 8 提交、21 檔。**保留研究分支，主線收裁決，不整併。** 舊交班指示已過期，兩組專用工程試件尚無通用授權契約，無需把凍版試件變成部署依賴。後續只移入通過相容驗證且有使用端的最小實作。回退以原 main a72a268 與兩份凍版為準。未啟動舊實驗、物理重播、學習或持出。

|交回項|主控核查與處置|
|---|---|
|[准入 c5db2b8](https://github.com/Yojui-Zhang/GENESIS/blob/c5db2b8/docs/I1_EVIDENCE_ADMISSION.md)|採納 EVTEC 與 R6 暫停。時基、指令可知性與私有後果仍不足。|
|[接觸 fa285ed](https://github.com/Yojui-Zhang/GENESIS/blob/fa285ed/docs/I1_NATIVE_CONTACT_RETURN.md)|收限定兩體工程證據。19 檔 512753 B，107 次命令，98 零退出及 9 預期非零，含注入回滾、越權、重複衝突和舊格式拒絕。歷史讀取不算感測送達。|
|[派送 6a5c93b](https://github.com/Yojui-Zhang/GENESIS/blob/6a5c93b/docs/I1_PRIVATE_OBSERVATION_RETURN.md)|收可信監督程序下的限定派送。15 檔 306584 B，4 階段、106 筆紀錄。8 個來源中 1 滿列丟棄，7 入列中 5 送達、1 撤權失效、1 重啟遺失。另有 1 跳過採樣。未證敵對環境隔離、B 的私史或自主決策。|
|[再次作用 287037b](https://github.com/Yojui-Zhang/GENESIS/blob/287037b/docs/I1_REPEAT_ACTUATION_FEASIBILITY.md)|確認 MAB §9.1 後續行動缺口。以有理數獨算 tick 25，無第二作用的 A 位置 43/240 m、動能 5/16 J；有第二作用的 A 位置 169/480 m、動能 65/64 J。均為紙上預期，非實測。|

**覆核方法**　在交回工作樹依兩份 CUSTODY.json 核對 34 份本機檔案長度與 SHA-256。用 SQLite mode=ro、immutable=1 讀取 10+4 個接觸庫，排除專測舊格式的 fresh-legacy.db。按 id 核 parent、空 history，以 Qt 大端長度前綴重建 manifest、id、parent、前摘要、state、request、event 的 SHA-256 鏈（根前摘要為 null），43+24 列全符。另按 AB、C、D1、D2 日誌核 seq、來源列摘要、tick 與 grant，以 A 位置重算 7 個入列封包，按 session 與來源配對 5 個派送幀，逐位核對 probe PID、輸入及 echo。這是原件一致性核查，未重新求解所有物理軌跡。

**為何只先抽取相容介面**　World::submit 在交易內依 request key 去重；同鍵重試已有保護。Broker::apply 卻在提交後才檢查部分排程及 pending 條件，例如果無待派資料時撤權，World 可先提交 R，Broker 隨後才因要求 pending 而拋錯。此為程式靜態反例，並未在封存紀錄中實測。新版必須區分已提交與派送結果，不能把異常當成授權以新鍵補做。Probe 目前固定回 J 並 echo，沒有證據顯示它理解讀數。下一步見[唯一排程](PROJECT_PLAN.md)。

## I1 projection

Codex · 287037b → [1033d4a 事前約定](https://github.com/Yojui-Zhang/GENESIS/blob/1033d4a/docs/I1_PROJECTION.md) → [d9e6f14 工程結果](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14/docs/I1_PROJECTION.md)。只讀 24 列投影、5 幀一致。五個新根涵蓋撤權、重啟、錯票、回滾、提交後稽核故障、錯 ACK 及同鍵去重。第二輪驗證器重複解碼失敗，修正後第三輪通過，停止採集。保留 console/i1-projection，不整支合併；main 無新執行期依賴。舊版一次作用限制不變，未驗跨程序持久授權或再次施力。恢復至 287037b 只需切換研究基準，不改原始庫。

## I1 Dot return

[Dot 封版索引](https://github.com/Yojui-Zhang/GENESIS/blob/f8068ac6bf024050fa9d3cc67c905bcc08aaec0e/research/i1_review_index/README.md)。主控核對 15 個遠端 SHA、共同基準 37b0410 及差異均限 research/。19 項並非獨立樣本。僅重跑 H01 與 PE2，其餘按收據分類，未複驗，不整支合併。原件與負例保留於索引的固定提交。

- H01/H02、T01/T02、C1/C2 採可辨性檢查。P1 只規定 11→12 一筆，無更早本人派送。合成 H01 延續 6/6、清空 3/6，解析同分，同史負控 6/12。先證明不同私史有用，不能借別根或用合成通訊充當經驗。
- PE1/PE2 採缺測界。PE2 兩機制可見日誌相同，作用後缺一半，真收益分別 +1/8 和 −1/8。界跨門檻留未知，不能只報有結果者。
- SM、VR、VC、VG、ET 保留原發版本與跨版誤歸反例。缺可信採集身分及交易證據，不接通用路由。QC、BV、LB、LC 保留已付與已收分帳，32 B 壓縮只列候選，尚缺實際呼叫端與淨收益。SRC 兩案見[來源](docs/SOURCES.md)。不重開 M04、資料准入或正式持出。
- 抽查命令如下，兩份標準輸出逐位元相符。[舊請求反例](https://github.com/Yojui-Zhang/GENESIS/blob/d2fe441/docs/I1_REQUEST_REVIEW.md)為主控獨立檢查，未開庫，未驗正式雙向隔離。

```bash
set -eo pipefail
git show 38e9bdc:research/i1_private_history/h01.py | timeout 30 taskset -c 0 python3 -IB - | cmp - <(git show 38e9bdc:research/i1_private_history/H01_RESULTS.json)
git show 512ca96:research/i1_policy_evaluation/pe2.py | timeout 30 taskset -c 0 python3 -IB - | cmp - <(git show 512ca96:research/i1_policy_evaluation/PE2.txt)
```

<a id="dot03"></a>

## 2026-12-25 · Dot 03 主控覆核

[12a5693 原件](research/i1_evidence_03/README.md)僅含預登、來源判斷、設計及反審摘要。03A 三案零准入，03B/C 未做，03D 紙案限定收件。Gemini 逾時僅部分意見，無完整簽核。主控核對提交及邏輯，未重取來源或獨立驗證其資料。工具無法取用不代表資料不存在。原件後段已撤回對外詢問。

**保留**　只用決策前真正可見的資料與已接受的計畫配對。實際履行只作事後稽核，缺測與不履行留分母。先分開問早期讀數有無額外預測資訊，以及候選方法能否勝過同資訊解析法。兩者均不能回答另一個未選動作的收益。

**限縮**　03D 的較暖若指當下較暖的牆體，固定其他條件時可推得較大的瞬時室溫斜率。不能自動解讀為先前較暖的空氣。取兩次運行的空氣、牆體溫差向量，假設相同外部輸入，歸一化線性差分動力學 dΔ/dt = [[−2,1],[1,−2]]Δ。經 ln(2) 個時間單位，同向與反向模態分別衰減為 1/2、1/8，轉移矩陣為 [[5,3],[3,5]]/16。以精確分數核算，(−3,5) → (0,1) → (3/16,5/16)。當前室溫相同時，先前室溫較低的一方，未來反而較高。這只是反例，並非 RICO 參數或實測。若牆溫、趨勢本來可見，兩者已非同當前條件，不得遮蔽來製造增益。方向與可辨識誤差須由獨立校準或物理依據事前確定。

<a id="i1-resolution"></a>

### I1 主控 · 是否值得申請 03D 採集

**本輪不申請四根採集。** 核對 origin/main=d69ab93、遠端分支提交時間，以及本機 workspace 同檔案系統一般檔案（mtime 晚於 12a5693 提交時間者為零）。未找到新增合格清單。時間戳僅篩查新增線索，不能排除保留舊時間的檔案，也不證明外部資料不存在。未接觸受阻來源。以下只推導[前述反例](#dot03)的解析限制，不重啟 03B/C、模擬或物理試驗。

**先判定量測能否區分。** 對該雙狀態模型的兩根差，假定相同輸入且等間隔取樣。兩模態衰減 a、b，則每個 x∈{a,b} 都滿足 x²=(a+b)x−ab。故真室溫差 D 滿足 D₊=(a+b)D₀−abD₋。當現在相同，歷史差只剩 ab 倍且反向。這也給出一個同資訊解析對照，不能把它的解題能力算給學習器。

以 d 表示量測差，每根每次溫度絕對誤差 ≤ε（含時間偏移），各根額外遞推殘差 ≤ρ（含外力不一致及模型誤差），0<a,b<1。三角不等式給出未來量測差 d₊ 相對 (a+b)d₀−ab d₋ 的保守半寬 2[(1+a+b+ab)ε+ρ]。若 d₀=0，要靠此界保證兩側量測順序，須 |d₋| > 2[(1+a+b+ab)ε+ρ]/(ab)。前例 a=1/2、b=1/8，用精確分數核得 1+a+b+ab=27/16，故為 **54ε+32ρ**。等號仍容許零差。此數僅適用反例；區間重疊代表此界無法保證方向，不能推論私史無用。預定絕對閾值 θ 仍須兩根各自跨在正確一側，僅知差值不夠。接受相同控制計畫不保證相同實際熱輸入，不能設 ρ=0 或事後按履行篩根。

**最小復審材料。** 有合法根清單後，先用獨立校準的等距響應、感測精度、時鐘及擾動界，對照允許工況內可形成的早讀差上限。若連上限也不能超過保守界，暫不投入此固定時距的方向試驗。若上限可超過，仍須證實共同支撐與事前 θ，才值得審查採集。缺校準、非等距或多模態不符時不得套用本式。不可依測試結果挑選時間或根。

**缺測會改變採集價值。** 依 [d69ab93](native/world/delayed_residual.hpp)，兩根的父與校正預測距離相同為 g，僅一根有結果時，已知改善最多 g，缺測下界 −g，故兩根平均改善下界必 ≤0。另一對若屬同史負控，不能拿來補正例。單對只檢驗可辨識性，不能當 03C 的獨立留出或正收益證明。

<a id="i1-digital"></a>

### I1 數位回饋來源與蒸餾隔離

19589c3 的 [情緒樣例](configs/emotion_train.example.jsonl) 三訓練、一驗證，四個不同 family。previous 是給定情緒，target 是指定標籤。沒有連續本人送達、決策切點或獨立後果。[R14 練習](docs/R14/L/REPORT.md)測語意計畫，亦不能把不同題拼成一人私史。僅針對所查入口，未認定全部數位來源不可用。

原 distill_events 允許 test 進教師，未保護既有接受與拒絕檔；場景僅保護接受檔。以替身教師與暫存路徑重現四項失敗，不能反推歷史權重曾污染。兩路現共用全批預檢，先擋 test 與原有輸出，再送事件或提示詞。CLI 仍可能先載入教師。暫存兩檔後以同檔案系統硬連結排他發佈，接受檔最後出現。需支援硬連結，中途斷電可能只留拒絕檔，此時保留原件並換新輸出名，不能當已完成。非雙檔崩潰原子交易。

CPU 隔離 Python 環境移除 PYTHONPATH、停用 pytest 外掛自動載入，執行 `python -B -m pytest -q -p no:cacheprovider tests/test_v8.py tests/test_gre_v101.py -k 'distill or emotion or agent_memory'`，13 通過、63 未選，含發佈衝突、暫存情緒小訓練及記憶回歸。未使用真教師、未放行正式資料。

<a id="i1-receipt"></a>

### I1 既有回條的適用範圍與數值失效

[模擬端](scripts/study_active_view.py)由同一初態計算軌跡及末點，兩實作與公式互核只證數值一致。[逐批控制器](scripts/study_receipt_stream.py)的 plan 讀方差及歷史係數，settle 收所選通道的回覆，truth 在批次外供評估。跨批留下的是通道統計，沒有同一工具會話中獨立執行結果的送達證明。不可直接據此做本人歷史清空主評。[R4u](docs/R4U.md)、[R4v](docs/R4V.md)、[R4w](docs/R4W.md) 原否決維持，未重跑。

03e279f 的 [ReceiptMemory](genesis_lite/world/receipt_stream.py) 在先驗零、兩變異數各 .5 時，同側兩筆 1e154 的分數各可表示，加總卻可靜默成 inf，裁切後 factor 仍為 1。分兩批累積也可在拋錯前污染兩側。這是極值工程反例，沒有證據表明它造成過去實驗失敗。現拒絕非有限通道和，整批運算成功才替換累計。缺件仍照原付費定義計數。

[回歸](tests/test_receipt_stream.py)三個新增案例舊版全敗，修正後單 CPU 執行 tests/test_receipt*.py 與 tests/test_active_view.py 共 95 項通過。另以 NumPy default_rng(1225) 每種策略重設，32 批各 128 列，依序抽兩組 [0.01,0.5) 變異數、標準常態回覆、均勻 <.25 缺測遮罩、雙欄標準常態先驗。沿原 plan 決定通道，與 03e279f 逐批比較動作、後驗及全記憶，64 批逐值一致。僅離線工程回歸。

<a id="i1-digital-pairs"></a>

### I1 數位經驗 · R14 公開原生回條配對

**不採作記憶清空主評。** 只讀 [717c131 的 N](https://github.com/Yojui-Zhang/GENESIS/blob/717c131/docs/R14/N/results.jsonl)及 [Q 公開練習](https://github.com/Yojui-Zhang/GENESIS/tree/717c131/docs/R14/Q/public-D2)，未重跑 R14、未讀盲組。事前問題為同請求摘要和種子下是否有不同原生結果，且早期回條是否真正送達。只核對封存欄位，沒有重新驗證原二進位或網格。此處去重不改原研究分母。

- 用 git show 717c131:docs/R14/ 下 N/results.jsonl 和 Q/public-D2/conditions.jsonl 各自的 SHA256SUMS 核檔，02-native-sealed.json 則對 03-score-sealed.json 的同名摘要。N 共 33 列按 invoked 留 21 列。Q 共 72 列按 native_status 排除 30 個 NO_CALL，餘 42 個 PASS，按 arm、seed 對上 02 的九項 calls。30 個 NO_CALL 也全有 native_verified=true，故驗證標記不能計為派送。
- 用 (request_sha256, seed, report_sha256, mesh_sha256) 取交集，恰為 Q 的 12 個 gold，與 02 的三個 existing 批一致。63 個執行列共 51 種紀錄。N 的 pinned_direct_R12_C 三列與 direct_control 一列缺同款逐列版本欄，保留 3 PASS、1 UNVERIFIED 另列，不據此推定版本。其餘 N adapter 的 engine、converter、manifest 摘要均與 Q 的 pins 相符。
- 可比的 59 列去重成 47 種紀錄，以 (request_sha256, seed) 分 26 組。11 組單筆（10 PASS、1 FAIL），12 組各兩筆、3 組各四筆。重複組共 30 個組內組合，全部 PASS 且同組網格摘要相同。組合共享紀錄，不是 30 個獨立試驗。固定猜 PASS 已覆蓋所有重複組，唯一失敗沒有同鍵對照。不能據此推斷記憶無用，亦不能按結果先挑失敗再改配對鍵。
- 沒有把原生結果連回同一個體、送達時間上界和下一次決策切點的證據。原生成功也不能當作語意正確，Q 的 42 個 PASS 中有 24 個 semantic_ok=false（含 12 個 gold 在內的 42 列中，gold 全對）。禁止把事後語意裁判當作當時的個體輸入。

**下個可改變決策的條件**　優先選有持續內部狀態的數位服務。要求相同合法當前輸入下，早期回條能辨識尚未直接可見的狀態，並有權限與時間證據。若狀態已直接可讀，須給清空臂相同資訊。若差異只來自獨立隨機噪聲，也不值得試。不得刻意遮蔽合法資訊、拼接不同使用者或把版本差當成個體學習。未授權新增採集。
