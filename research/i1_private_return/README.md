# I1 有限私史與主動求證｜人工開發對照

**接班。** Dot 研發 → 主控獨立審查。唯一支線 `dot/i1-private-return` 從已 fetch 的 `origin/main` **457beea838c33975fde96de752dfb9693c8d16e6** 建立獨立工作樹。來源：`docs/DOT_I1_I2.md`。不從私人根分支衍生；不合併或更新 main。

**單一問題。** 有限私史能否讓同一個體選對要問的來源，並以其後本人實際獲得的回饋改變下一次判斷？本班是離線開發，不以人工資料、程式回歸或文件審查宣稱自然學習、正式驗收或意識。

## D0 預登（先於盤點）

- 只核對工作單、架構與需求、來源/交接、既有 F1/F2、生活反證、M04、工具與既耗預算。輸出：合法可做/禁做、最新來源、既有負例、可疑重複項、下一個會改變判斷的缺口。
- 唯讀 Git 與本機靜態來源，禁跑世界、重跑舊樣本、開啟封存資料；不下載、不改共享環境。基準或分支不符則停。所有提交限本目錄與必要的隔離測試。
- 單機、單 CPU，無 GPU。工作單上限：每段 15 CPU 分鐘與 1 GiB 峰值 RSS，全班 120 CPU 分鐘、暫存 256 MiB；舊項更緊限制優先。D0/D1 不編譯、不建立資料集、不執行歷史程式。分開報命令量測與未量測交接成本，不把失敗、未測當通過。

### D0 結果：合法接班、停止舊批擴張

- HEAD 起點及 `origin/main` 均為 457beea，交接基準 716b442 為祖先；原工作樹未寫入，既有同題分支未撞名。預登與遠端回條皆 ce2a1e8fdf17810b3ded6490deaf9b67fb57a5e8。依發起人最新指定，主控以 git worktree move 原子移動該乾淨工作樹到原倉庫的 `workspace/local-archive-20261228/worktrees/GENESIS-dot-i1-private-return`，HEAD 與遠端不變，後續均使用此獨立工作樹。
- 閱讀 AGENTS、HANDOFF 首段、PROJECT_PLAN 當期裁決、DOT_I1_I2、AL-1.4 §0、5–6 及相關條款、MAB-1.1、CONTRIBUTING、SOURCES、F1/F2 與生活反證、I1-M04。有效邊界：D0–D6 及條件成立的 X1/X2 只限當期離線；F2 活會話（含 W 新根）、F3、舊批重跑、E127、P1/J2、正式世界寫入、IPC、開庫、實機、ENV-AC02、主評與持出未准。各項舊許可與次數不復活。M1/M2、架構與正式門檻不變；只有主控可合併、收件和放行。
- **既有工程證據** F1 人工 tick 9/10 往返（10024/9960 B）與 32/32 拒絕；F2 模擬前綴（53457/57838 B）與 36/36 拒絕；跨程序交付 2/2、兩種錯誤摘要/綁定拒絕。這是 32+36 個既有負例，非本班重測，也不證切點來自真會話、Session/物理可續行或學習。其前班記錄：F1 1.12 s、隔離預檢 3.29 s、五程序 6.14 s（不可相加當成精確 CPU 總額/世界步數）；已有 C/W 母批共 28 推進、56 決策、60 回條，禁止補跑或重抽；沒有獲准的 F2 活會話。
- **已有失敗與反證** E126 兩份近史即重現 41/41 側查、距離鍵代價 27 大於近距離規則 22；E120/121 無同完整當前且不同私史/動作對、三次鍵方向可交替，消融改提案但最簡規則重現 14/14；E96 四條全史相同至首次分歧前、E98 截尾不證長期收益；E123 C/W 僅第 9 步一次同前綴成對分歧，控制器只需當前感測與期限，無第二次自然分歧。M04 256 根的主動分配平均增益 3.955 點但變動漏翻 21.484% > 20%，不升級；規律翻轉與感測位翻轉同軌不可辨，不能判因。此批不重跑，也不以更多人工保存點補正例。
- **當前缺口與下一決策** 歷史同軌結果不能證明個體更早私史必要，也不能證明何時自行查證。D1 只比較指定來源的 Session 實際續行欄位與 F1 codec，找最小不可恢復欄位或靜態相符但尚未測的邊界；無完整續行證明則 HOLD，不擴建 codec。D2 專注同近史異早史及全合法回覆相同的異果對；來源/答覆不向代理洩漏隱藏機制。不同於 M04 的既有四場景固定查詢。無決策價值即停其設計。
- **主機與費用** ES912 Linux x86_64；`g++` 9.4.0（C++17 可用性待 D3 編譯）、標準 `python3` 3.12.2、`taskset`/`timeout`/`prlimit` 有路徑、CPU allowed 0–11。執行器未授權沙箱報 bwrap 缺失而未起命令；授權環境有 `/usr/bin/bwrap` 0.4.0。原 `.venv/bin/python` 與 `/opt/venv/bin/python` 在本工作樹/指定路徑不存在，快取隔離的 Python 3.12.16 可報版本；套件版本/隔離功能未驗、不自行安裝。D2 起標準庫，原生執行單 CPU，需以有上限的命令運行。D0 沒有任何研究編譯/資料/舊實驗，故老批用量保持原值、不重置，當班實驗 CPU 0 s、暫存研究產物 0 B。D0-A/B/C 的 `/usr/bin/time` 靜態核對共 0.12 CPU s（最大 RSS 5020 KiB；預登、Git 網路等管理命令未計到實驗跑量），一次未起的沙箱命令另列。各段須逐次記錄含失敗或重試，全班額度不能按人乘增。
- D0 檢查命令類別：`git status --short --branch`、`git rev-parse HEAD`、`git merge-base --is-ancestor 716b442 origin/main`、`git show origin/main:<上述文件>`、`git rev-parse 2911d73^{commit}`、`git ls-tree -r --name-only`、`command -v`、`python -V`、`bwrap --version`。僅既有文件與來源索引；不打開封存日誌、資料庫或權重。

## D1 預登：同版續行資料映射（不實作、不執行）

- 指定原碼 `2911d7397f338639f18eeb0fe9bf3d5ce64cc4dc:research/rd01/deadline_local_recheck/experiment.py`，及本班基準 `457beea:research/i1_cut/{codec.py,prefix.py,check.py,preflight.sh}`。可讀依賴的固定版本原碼和文件；只作靜態列舉，不 import、不初始化 Session、solver、不讀舊活資料、不產生新世界。
- 逐項列出 Session constructor 與 step/read_guard/emit 的讀寫狀態、F1 編解碼欄位與解碼型別、狀態來源和復原拒絕條件。優先確認 (1) 建構不重發 mount，(2) 外層及模組累積費用分開且不能歸零，(3) 死亡/達上限、未結/遲到回條及部分 emit/異常提交，(4) 物理世界、ledger、pv、每人 Own、原步計數、待釋放、輸出前綴與綁定摘要。
- 验收僅靜態證據：若發現首一不可恢復資料欄位或缺失入口，列原碼定位及最小拒絕（不寫第三套保存點）。若可恢復欄位均有，仍不視為已執行續行；不能證成完整同動作逐拍等價即 HOLD。既有工程檢查 68 個反例不重跑，F2/F3 維持未准。只做文件差異檢查。下一段 D2 不等待 F2。

### D1 結果：資料欄位靜態對應，續行 HOLD

預登 e8606a29cc21316e811e207175af0dd9cf5835a5。只查固定 Git 原碼。以下行號均據 2911d73 的 `research/rd01/deadline_local_recheck/experiment.py`（E），F1/F2 據 457beea 的 `research/i1_cut/codec.py`（C）和 `prefix.py`（P）。原 manifest 摘要 f9a70e7a781cadff06a840c5b0d4f80bae788ce5d1597a85ea6c92eb601e8fe2 與 C:7–9、check.py:13–28 相符；原 experiment.py SHA256 63531b4cae9be83e6cd1e61f877ade4464dbd3c91e827b5a06033c04a102bd99。physics.py/geometry.py 分別為 98ef9cb3caeba7357c4e4bb2fb3e18c751a5eb9561e4739986e0df83a8ed089b / 4a4ec3ebda2fddf18027df90da6e8eddb82c1163145892fa5605ba46d218c8e2，與原 run.py:11–28 固定摘要相符。未聲稱重新核驗整份實際執行映像。

| 原續行狀態 / 位置 | F1 可恢復資料及最小拒絕 | 只作靜態判定 |
|---|---|---|
| `Session.policy`：E:593–595,318–357,651；C/W 共用固定當前封包函式，非學習器 | C:19,40,92–95、P:34 僅允許固定 C/W、綁前綴 law。無任何額外策略記憶或跨步 RNG 狀態可載；未知策略拒絕 | 有映射，非一般個體 checkpoint；不能把本試件當原生自主學習 |
| `self.w`：E:596,635–672,684,696；World 全欄位含 motion、motion_start 與位置速度 | C:14,57–61,65–66,79,131；以 World 型別解碼並 canonical roundtrip，核 admit、世界摘要與 Ledger 一致。P:67–69 核末世界/raw/locations。不能僅憑投影替代全 World | 有映射 |
| `self.physics`：E:597,684；固定 physics.py:12–13、62–119 與 geometry.py:50–101 | 沒有序列化 solver 物件；該固定 ReferencePhysics 唯一屬性是預設 ReferenceGeometry，幾何方法無跨步可變欄位，既有步進使用傳入 World 的深拷貝、time 與當前數值。原始版本和精確環境相符時可構成新參考後端；任何不同後端/未證隱狀態拒絕 | 靜態未見必要的 solver 隱欄，但不等於跨程序數值一致；這是 **Python 參考求解器**，欄名 native_calls 不是 C++ |
| `self.l`：E:449–476、487–552、749–835；完整 Ledger 19 欄，含 reserve/locked/available/waste/offsite、pending、K、retired、paid/missed/resolved/grants、process/release、cadence/phase | C:15,41,55,59,79,98–112,132；重新建 Paid、Grant、Process、Pending、Release 原 NamedTuple 型別，驗 11 token 唯一分區、支付期限及歷史/claim 去重、K2、來源綁定、FIFO 與 old pending 的到期。拒絕分區、重複索取來源、角色、pending/release 或 cadence/phase 異常 | 有映射；不重發舊支付、授權/歸屬與釋放事件。無法只以 World 或 locations 恢復 |
| `self.own`：E:172–184,216–226,302–312,612,644–646,697,837 | C:16,63–73,80,133；Own 與 Channel 復原，兩者順序、tick、pv、grant/maintenance、due_in 與當前世界/帳本/track 一致，缺一人或錯配即拒絕。P:55–66 各回條缺 pv，以同拍 raw 重算完整 Own 摘要，最末核完整回條 | 有映射；個體只可見其本人封包，完整 cut、ledger、另一份 Own 和前綴必須限監督/世界層 |
| `self.rays,self.local`：E:609–611,643–644,697,732–743,836–845 | C:17–18,61–62,80,93；以固定 ReferenceGeometry/Renderer 的當前值核感測、可達。P:65–66 對雙回條末部；雙存活且無 role_patch 時 committed_local = native_local（E:392–409,806–809,836），才可使用單份 local 還原。拒不同值或失去一人 | 有映射，在限定雙存活切點 |
| `tick,native_calls,callbacks,receipts,ray_count,terminal_receipts`：E:598–599,610,625–627,681–682,696–700,895–898 | C:20,44,82,94 精確六元組 `(t,t,2t,2t,24(t+1),0)`；t 從 Ledger 等同 World 時序，下一步原 `time=t*DT`（E:636,666,674,684）。初始兩回條已發但 receipts 不計、初始 24 rays 已計；拒計數錯一或失配 | 有映射；不能把 2 個初始收據重收/重扣 |
| `action_counts,outcome_counts`：E:600–601,703–707,897 | C:21–22,45–55,81–82,94–95；僅 Choice.reason（非 action），sum=2t、LOCAL_AVAILABLE 對 l.resolved、outcomes 對帳本。P:49–50,70 從逐拍選擇理由核算總數。任一不符拒絕 | 有映射；字典可變，雙副本不可共享 |
| `role_patches,terminal_raw,initial_passive`：E:602–604,639,647–648,701–702,727–728,806–809 | C:23,39–41,57–60,90 明拒曾退休、有 miss/角色補丁或 terminal_raw；因此兩欄初始空可推得，而初始 passive 保存且比較當前 raw[2:]。P:49 拒 role patch；C:40 綁前綴。C 不單獨證 passive 是可信母線初始物，需外部真實 mount/pin 保證，不能由同一可偽造 cut 自證 | 有映射（空欄由限定導出），不恢復終止者 |
| 模組 `raw_bytes` 與輸出因果邊界：E:41–83,650,679–709 | C:24–25,42–43,82–83,95 保存已計含換行 bytes 和 prefix_sha；P:9–16,24–70 核外部 cut/prefix pin、完整行框、當步父 world/ledger/request/Own、末雙回條、理由總數與實際長度。沒有完整 prefix 或由同一消費端自簽均拒；不得向個體暴露前綴 | 資料可載；目前 preflight 兩端只讀、明驗 raw_bytes==0，沒有活恢復入口能安全重設已用量 |
| 原終止條件/外層：E:635–639,881–902 | C:39–43,90 只取兩名存活且 0<t<16 的已提交下一決策前。若任一死亡、到上限、資源截尾、無第二回條、非零退出或未完成 commit 不准恢復；W 母線第一個雙活 pending 必須由未來獨立監督確認，不是 C 的通用 cut 推得 | 另需外層准入與計費，現有人工保存點不滿足 |

**首個無法僅從 Cut 恢復/自證的項目不是模型欄位，而是外部已交付的最後完整提交（真實母線 provenance，含完整輸出、成功返回與完整計費）。** 未見此限定雙存活、固定 ReferencePhysics 的額外不可恢復 Session 數據欄位；但這個外部狀態不在 F1 編碼裡，而目前無活會話恢復入口，因此 HOLD。最小反例純由原碼順序推出（未執行）：E:696–707 先將 w/l/t、own/rays/local 及統計全部寫成新值；E:708–709 才輸出 return 與 A、B 收據。E:60–66 的 raw_bytes 更在 print 之前自增。若最後 B 收據輸出中斷，read_guard（E:625–627）與 F1 內部欄位仍可能一致，C:88–95 的 capture 也僅依呼叫者聲明安全點，不保證 B 交付。P:14–16,39–66 可在受信的外部前綴上拒缺尾、缺行、長度錯一、錯位與摘要不符；若來源已自洽偽造 TICK 路徑，P:10 自述只查 framing/links、不查 reachability，不能代替實際成功返回及源端獨立監督。禁止為修缺口追加第三套人工存檔或把安靜的程式成功當世界實續。

**將來若另准 F2 的最小入口約束（不是此次實作或授權）：**
- 不能呼叫 `Session.__init__`（E:591–618）或 `run(arm)`（E:850–881），均從新 World/零計數開始並發 law/mount/初始雙回條，會重發副作用。建立新隔離程序的受信消費邊界，僅需裝配上表映射與同版參考後端；失配、非雙活或非准許 W/pending 安全點應在任何新作用前拒。既有 preflight.sh:47–66 還明確阻擋 Session.__init__/step/ReferencePhysics.step/_choose；其成功只證資料交付。兩程序不得共享可變 world/ledger/dicts 或隱式私史；讀取 Cut 的監督不進代理輸入。
- **獨立計費**：需先鎖定母線先前的累計 t/native_calls/receipts/rays、原模組 RAW_CAP=448976（STEP_BOUND=20480、FINAL_RESERVE=8192；E:41–47,74–76）、含換行真實前綴長度和摘要。在還原端同樣使用邏輯前綴已耗量，不從 0 計、也不重播前綴到 stdout。另以監督端實測記帳兩程序真正執行的 native step、CPU、RSS、寫出 suffix、boundary/metrics、臨時與對照開銷；同一已跑前綴不應重收為另一組新實驗。母線與還原端只走原限、至釋放後一拍、組合最多 18 步；任何完整執行不超既有更嚴限，資源不足就拒。原 run_batch.sh:5–6,50–53,70–84,85–115 限外層 24+1 s 與 1 MiB，raw capture 450000/role，來源/測量另計，不能把原 raw_bytes 當全額度或將每程序上限乘增。子程序筆數差或停止、缺/重複/錯序輸出皆不能用另一條軌補。
- F2 前綴須在源端實際 `Session.step` 正常返回、監督端確實收齊同拍 return 和 A/B、無論 stdout flush 是否成功均按真實完整行驗 pin、核查 terminal/cap/計量後才可發布。read_guard 只含計數、world/ledger/Own 摘要，不含 policy、raw_bytes、rays、local、counts、任何外部收件狀態。完整保存點的合法性不是 read_guard 相等即成立。未授權歷史重播、正式派送、F3、任意 tick 擴展或變更決策全部排除。

**決策** D1 靜態審查完成；F2 真實續行仍 HOLD，不擴建保存格式，不再跑 68 個人工負例。另一原生 Dot 獨立靜態反證同樣指出 Session 在最後回條前已更新、raw_bytes 在輸出前自增、ReferenceGeometry 未見跨步可變狀態；沒有與本判斷矛盾。不把一致的靜態意見當獨立實驗通過。待主控另准真實切點及計費交付，才可能由目前資料映射與最小還原入口檢查續行。當班直接進 D2，不等待 F2。

**成本、命令、未測項** D1-A–F 用 `git show <固定 SHA>:<指定檔>` 配 `nl -ba | sed -n` 或 `grep -nE`（experiment.py、codec.py、prefix.py、run.py、run_batch.sh、STATIC_BUDGET.md、check.py、preflight.sh、physics.py、geometry.py），並 `sha256sum` 固定 manifest、experiment、physics、geometry 的 blob。靜態核對共約 0.08 CPU s、最大 5284 KiB RSS（time 0.01s 顯示精度；D0 A/B/C 顯示加總更正為 0.11 CPU s，先前 0.12 為算術誤差）。不曾執行舊程式、世界、測試或提取封存日誌，實驗 CPU 0、研究暫存 0；當班實驗額度 120 CPU 分鐘未動用，後續單段仍限 15 分鐘（扣除 0.19s 已量測靜態工具時間若採更保守整班帳，Git/操作者開銷未實驗量測）。無資料種子、沒有新增逐根原件、沒有成功學習分數/獨立泛化。F1/F2 已有工程資料層結果仍原樣；新活會話/復原/物理、自然學習與正式驗收均未測。僅文件差異檢查、Git 引用/遠端 SHA 核對，不執行既有回歸。
