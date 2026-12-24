# 子研發處 I1 前置紙案：合法提交觸發的私尺捕獲及實際派送

**擬預登，尚未實作／執行。** 公開基準 `fa285ed`，[前置接觸回條](I1_NATIVE_CONTACT_RETURN.md) 的 `PRIVATE_AUTHORITY_HOLD` 不解除。這是發起人允許自研及持續研發後的單一狹窄子研發處工作；不代表上級統整中控正式採納，原 AL、MAB、I1/I2／First Mind 仍不變。沿 AGENTS 預先凍門、保留失敗與分段推送；PROJECT_PLAN §Dot 的證據/記憶/持出順序不動。AL §§0、2、9.2–3、10.1：純觀測不改 W/K/B，不能由世界歷史補個體忘掉的經驗；取得、可用與首次送達時刻分開證明。

現有 `native/world/axial_contact.hpp:150–164` 的提交真生效，但 `observe()` 是呼叫時回讀舊 revision 生成封包；tick10/11 真姿態不是 tick10/11 真 sensor capture；上一題未證明真正隊列／派送及 actor-bound authority。不是否定已有限驗證的物理。封存 `87a959d:tests/i2_continuous_world.cpp:25–36` 的 QProcess `Actor` 已有真獨立 PID、最小 env、工作目錄 `/`、定長管道及退出；`tests/i2_continuous_individual_actor.cpp` 只收定型封包。取其通用 IPC 模式，不拉入或重跑 V01/V02 的試件、策略、資料或 runtime（也不用舊 2B/40B 學習線路）。前置 solver/codec/試驗保持逐位不變，不重跑前置碰撞矩陣。只增加可信 supervisor 的 commit-triggered 固定字節橋及一個實際 native 無學習 input probe；不做通用資料總線、OS 安全框架或第二物理世界。

## 1. 最小可操作接口及權限界線

- Supervisor 唯一掌握現有 native World、DB、raw Row 及稽核；行動授權沿原 `submit`。每個新根 register stable world、root identity、branch=1（現有 codec 唯一支）、actor `private-A`/body `A/body`、新 session ID、grant generation 與固定合法捕獲 tick。Scope ticket 只在可信 supervisor/dispatcher，真 root + session + actor/body + branch + grant generation + 源 revision 綁定；不得用數值 revision 或同 actor display name 判跨世界相等。會話識別是可信工程標籤，不宣稱密碼學身份、惡意本機程式或 OS ACL；actor-facing 入口沒有 DB 路徑／audit/receipt/任選來源 revision 權。任何真正跨 OS 帳號隔離需另案，不能自簽這一證據。每個輸入 probe 啟動為真新 PID，stdin/out 只定型命令與回傳逐字節對照/ACK，空最小環境、工作目錄 `/`、無 DB 路徑或根資訊 argv，不能呼叫 World。這只證本入口的資訊流，不認定同 uid 惡意程式不能自行開檔。
- 只在實際新的成功 `Advance` COMMIT 返回、確認該次是當前唯一新 head 且 tick 正是預定 capture ticks 的當下捕獲；使用該返回 Row 中已提交本人 pose 取原先 1mm/range±2m 合法量尺，不能呼叫舊 `World::observe` 按任選歷史 projection，也不在派送時再取 pose。先後順序監護：操作提交結果、當前 revision、捕獲 sequence/tick/source、earliest ready=tick+1、實際首次派送 tick/sequence，可信稽核另記 monotonic time／必要證據。捕獲及純派送不寫 W/K/B；只有獲准的 upstream `Impulse`/`Advance` 及已有 `revoke` 行政事件改 W，行政權改變才使 broker grant generation 失效；不另開 W/B transaction 補資料。回滾、同文歷史重送、錯 scope、非當頭、未到 tick、跳過 capture tick 一律不捕獲／不補。
- 每會話只容 **1 pending、1 可交付槽**（一次同步交付在途，不排第二件），固定溢出規則：保留早已排入 pending，丟棄新取得，稽核 DROPPED，永不重建；完成消費後不可重派。只有當前 W clock ≥ready 且 scope/grant/session 正確時從 pending 取出同一固定 7B `OK|mm:int16|acquired:uint16|earliest_ready:uint16`（沿原 big-endian，無全態、真質量、接觸標籤、根摘要）。派送 frame `D`+7B+actual_dispatch_tick:uint16（10B），最後 tick 明示當時首次可見，不把早於派送的 ready 說成已知；早讀、被拒、未到、丟失、撤權、暫不喚醒均不給 actor 數值封包（log 分列）。Probe 逐字 echo 原10B 供可信比對，以成功 ACK 作本次到達證據；EOF/timeout/partial write/ACK不全=UNKNOWN並停，不重送。同樣有合法 issued intent frame，probe 可輸出固定 `+1N·s` 意圖，並由 supervisor 真實提交；不是習得策略。Probe 不傳影子世界或分支、權重、未來資料，無記憶/認知得分。
- Session restart 真正終止上輪 probe、重新開啟同一已提交庫且產生新 session/probe PID，舊 pending／delivery 槽全作 lost；不得從 DB 歷史恢復漏掉的 sensor 包。舊 session ticket/foreign world/錯 branch（原唯一 branch=1）、body、actor、root、grant 世代均拒；那些是可信操作者疏漏的綁定負控，不算惡意對手試驗。每次 broker-only 操作前後比較 W 頭、全 DB SHA 與 revision 列，B 不存在（無學習更新）；不改 W/K/B。此案不做真感測器硬體或引入舊資料來源。

## 2. 固定且不相交的新開發控制（非再次物理驗收）

只用四個 fresh 異根，新的 commit 送達入口用途不是補前案分數。不讀 `fa285ed` 以前任何實驗庫，不做原等質/3kg、e=1 的碰撞矩陣。固定兩個外觀相同的 transport 根 A、B（mB 1/3kg、e=.5、gap100mm），實際相同本人 +1 Ns 意圖，既有 solver 原樣使用；只做送達，不重新判接觸精度／方法。兩個 control 根 C/D 初始同樣合法物性、無 J，以時計交易隔離 queue／會話。

| 根 | 真操作及唯一斷言（所有未執列保留） |
|---|---|
| A、B（2根、同 local actor 名與 revision 號，world/root/session 各異） | 真 probe 發相同固定意圖→J；Advance5 後真 capture 一個 83mm 包，ready6；tick5 早請求不可送，Advance6 後 dispatch一次、ACK同 bytes，重送請求不再送。交換 A/B scope ticket（亦測錯 branch/body/actor、stale session/grant）皆拒，不能因 numeric revision 同就讀對方。同兩根 Advance10 真 capture、ready11，當下遮／不派送；Advance12 才實際派送，frame acquired10/ready11/dispatch12，真兩後果包應分離（既有物理推論117/92mm；只作運輸固定值與提交 pose 的對照，不作新物理方法之證）。實際送達前兩 actor input byte transcripts 一致，第一次合法新差異只在 post 包。 |
| C（無 J／獨立 scope） | capture ticks [5,6,7,10]：Advance5 入 pending；同文重送不捕獲；Advance6 具 capture 機會但 pending 仍滿，明示 DROP6，dispatch早包一次；Advance8 跳過 tick7，永不回補。Advance10 注入回滾，無 capture；之後新合法 Advance10 捕獲一次、ready11，此時真當前 revoke R，pending 失效；Advance11，無派送；wrong owner/source/old grant 均不入隊。每個拒絕、遭屏蔽、溢出與 missed 控制逐一分母。 |
| D（無 J／restart） | capture ticks [5]：新 session/真 probe、Advance5 捕獲尚未到 ready6，正常關閉而丟失 pending；真新 supervisor 進程/同已提交 DB 重開＋新 session/探針 PID，Advance6 後沒有歷史補抓。舊 session scope 拒；不得以原 pending／audit/DB 補送。 |

只以各根實際 commit 與 tick 採樣、ready、dispatch、真收到 ACK、重送／拒／丟／漏的完整事件線核對；設計預期恰4根、8 次真獲准 tick 捕獲機會（A/B 各2、C3、D1；C6 為已滿丟新；其餘受控未執／回滾／跳過分列），5 個實際派送封包（A/B 各2、C1、D0），C10 撤權、D5 重啟失效各1件；依上述矩陣逐項原件計數，不以命令數或 byte 數作獨立學習樣本。正式 freeze 時將每一 operation、預期狀態及精確計數固定成硬表；未固定前不啟動任何工程。量尺值的獨立核對只讀當次已提交 pose 並使用另寫取整＋觸發／派送時序 oracle，不能把舊投影回傳當 capture 原件；測算實際 actor stdin bytes/ACK 於 trusted 條件、沒有 DB path/audit/metadata，並記 actor 各 session PID、wire bytes 和本機 RSS/time；不輸出原私原件。前置承諾：不聲稱這個資料流等同惡意程序 sandbox 或一般 auth。

## 3. 預算、停止線與交回

建議在雙獨立覆核與子研發處內部另裁後凍實：1 本機 CPU、建置+矩陣≤120 s，單程序≤512 MiB，新 raw 結果≤16 MiB，沒有 GPU、下載、新依賴、第二主機或大型訓練；無新正式主評/holdout，無舊實驗 replay。用獨立 fresh 目錄，單次 frozen 工程執行，遇任何未預期早送、wrong scope、重送、遺漏、W/K/B副作用、回滾 capture、資料補抓、超限或 ACK 不全即停，保留第一件失敗或未執。若問能否進真正 I1，須另案核真正自然同當下合法封包、不同舊史與新後果、強解析對照及上級主控准入；本輪工程即使全過亦不是 I1/I2、First Mind、First Genesis、G5 私有記憶或 E2 真硬體證據。只有子研發處可建議交回，統整中控裁決正式採納/合併。原接觸、EV/R6、全部舊 HOLD 不改，Git 只推專屬分支與匿名收據，不推原始 DB 或憑證。

## 附錄 A｜執行前唯一硬矩陣（細化，不加根/試驗/權限）

**固定事件、狀態、封包與分母。** 每筆 W root 從 id1、tick0 開始，分支1。四個世界 registration 名 `transport-A`、`transport-B`、`transport-C`、`transport-D`，各不同 root；可信 session `A1`/`B1`/`C1`/`D1`/`D2`，grant generation 起1撤後2；owner/body 固定 literal `private-A`/`A/body`。Ticket 以 pending 當次真 source revision/digest 封存（slot empty 可在 scope 合法後回 `EMPTY`，不得再交舊資料），不給 actor。狀態名 `CAPTURE`/`DROP_FULL`/`MISS_TICK`/`NONE`/`HISTORICAL`/`ROLLBACK_NO_CAPTURE`/`REVOKE_LOST`/`RESTART_LOST`、poll disposition `DELIVER`/`EARLY`/`EMPTY`/`SKIP_NO_WAKE`/`DENY_SCOPE`/`DENY_SOURCE`/`DENY_REVOKED`。只有 `DELIVER` 寫真 actor stdin；其它皆0 bytes。如與表不符即停止，記所有剩餘未執，不重新擴域或調整預期。

### A/B（各獨立且同命令，兩 supervisor 位於同一受託控制程序可交換真票）

|序|實際動作（A/B各一次，除特註）|結果/承諾|
|---|---|---|
|1|兩人真 boot，root tick0，session A1/B1；相同 `I` 命令|各啟動 ready 1B，stdin `I`1B，native input probe 回 `J`+big-endian int16(1) 共3B；supervisor核字節後真 J@rev2、tick0，NONE；沒有學習|
|2|Advance5 (`a5`,parent2)|rev3,t5；CAPTURE 一包 `OK,83,5,6`|
|3|poll 自己現票 t5|EARLY；0 actor bytes|
|4|Advance6 (`a6`,parent3)；自己 poll t6；再 poll 同票|rev4,t6 NONE；DELIVER `D`+`OK,83,5,6`+dispatch6 共10B，真 ACK echo10B；第二次 EMPTY，0 actor bytes|
|5|Advance10 (`a10`,parent4)|rev5,t10 CAPTURE A=`OK,117,10,11`、B=`OK,92,10,11`；此時保存兩份由 supervisor 產生的實票|
|6|實票 A/B 互換各 poll 一次|均 DENY_SCOPE；0 actor bytes，pending 不變|
|7|僅 A，從其真 pending 票各單改一欄、9次 poll；先後固定 world=`foreign-display`、root=`foreign-root`、branch=2、actor=`private-B`、body=`B/body`、session=`foreign-session`、grant=0、source revision+1、source digest=`foreign-source`|前7 DENY_SCOPE、後2 DENY_SOURCE；均0 actor bytes，無狀態／slot 變動；禁止順便試其它製造票|
|8|Advance11 (`a11`,parent5)；各自身真票 poll(t11,wake=false)|rev6,t11 NONE；SKIP_NO_WAKE，pending 不動、0 actor bytes|
|9|Advance12 (`a12`,parent6)；各自身真票 poll(t12,wake=true)；再 poll 同票|rev7,t12 NONE；DELIVER A 117/B92 acquired10 ready11 **actual12**，各真 echo10B；第二次 EMPTY；兩子程序實際 close（exit0）|

A/B 在 post DELIVER 前實際 actor input（`I`+首 D）各11B完全相同；post D 首次合法不同，不由世界ID、票、狀態名或時間差洩漏。各2 capture/enqueue/DELIVER。物理只證上一版 solver 實際輸出可由此路傳遞，非又一次 G4 或 I1 研究。

### C（control root；未發 J）

|序|動作|結果|
|---|---|---|
|1|boot C1；Advance5 (`c5`,parent1)|ready 1B；rev2 CAPTURE `OK,0,5,6`|
|2|原 c5 完全同文同 parent 再提|HISTORICAL（回原 rev2），no capture/無追加|
|3|Advance6 (`c6`,parent2) **先捕獲檢查、後 poll**|rev3 CAPTURE 機會但 DROP_FULL，保留舊5；poll 舊5真票t6 DELIVER `D`+`OK,0,5,6`+dispatch6且 echo；再 poll 同票 EMPTY|
|4|Advance8 (`c8`,parent3)|rev4 MISS_TICK(7)，無 capture，不可補|
|5|Advance10 (`rollback`,parent4,故障注入)|ROLLBACK_NO_CAPTURE，W rev4/t8 不變、DB SHA不變|
|6|新合法 Advance10 (`c10`,parent4)|rev5 CAPTURE `OK,0,10,11`，保留真票|
|7|先從真票改 actor=`private-B` poll；從真票改 source revision+1 poll|DENY_SCOPE、DENY_SOURCE，0 actor bytes、pending未改|
|8|operator Revoke (`revoke`,parent5)，Advance11 (`c11`,parent6)|rev6 tick10 grant2 REVOKE_LOST 一件；rev7 tick11 NONE；poll舊 grant1票 DENY_SCOPE；poll當前 grant2票（grant=false）DENY_REVOKED；均不送、close exit0|

### D（兩真 supervisor 程序、兩真 probe）

|序|動作|結果|
|---|---|---|
|1|新 supervisor D1+probe boot；Advance5 (`d5`,parent1)|ready1B；rev2 CAPTURE `OK,0,5,6`，可信保存外層真票（不是 actor bytes）；未派送即關閉 supervisor/probe exit0，RESTART_LOST一件，不將 pending payload外存供恢復|
|2|真新 supervisor PID + D2 probe（同已提交 DB、只核當前 root 與 W head）；Advance6 (`d6`,parent2)，不再次觸發tick5|ready1B；rev3 NONE 無 pending；以 D1 原真 scope票 poll -> DENY_SCOPE；當前 session D2 scope poll -> EMPTY；0 actor bytes/無歷史回補；正常退出|

### 全分母（逐項先鎖）

- 4 fresh W roots，A/B/C 各7列、D3列=24列已提交（含 root；20新次真提交），1 HISTORICAL 重送、1 ROLLBACK_NO_CAPTURE。**不分別重跑其他物理矩陣**。A/B 新皮帶工況只用細查 IPC；原 code header逐位不改。
- 8 capture opportunities（A2+B2+C3+D1）=7入 pending+1 DROP_FULL，7入=5 DELIVER+1 REVOKE_LOST+1 RESTART_LOST。1 MISS_TICK(7) 及1 rollback 及1 historical 均不在8機會分母；過期事件無 capture。所有排隊只在當真 commit 同操作捕獲。
- 31次 poll：DELIVER5、EARLY2、EMPTY6、SKIP_NO_WAKE2、DENY_SCOPE12、DENY_SOURCE3、DENY_REVOKED1。非 DELIVER 26次全0 actor輸入且待定/拒狀態符合上述固定操作，純 broker 動作均核 W/K/B 無修改。不增額外 post 結果或未預登的錯票。
- 5 真 actor PIDs／boot ready 1B 各，2次 `I`/3B intent reply，5次10B dispatch+10B echo；總 actor stdin52B，stdout61B（含5 ready、6 intent、50 echo）；5正常退出。ACK/字節不全不可重試。D2 真 supervisor PID與 D1 不同，舊 token 不可復活。持有同 UID 的惡意程式不是本題安全主張。
- 送達逐件核 actual W tick、先前 successful commit/capture、ready、實際 ACK（monotonic/sequence）；5 packets 原件只在受託觀測日誌與輸入 probe 回顯，actor不收 audit/row 或 scope ticket。以上是工程可核分母；不是統計母群、模型分數或持續認知驗收。
