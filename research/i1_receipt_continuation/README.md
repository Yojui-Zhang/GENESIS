# 有限本人回條延續：漏題身份與零剩餘期限的單元工程試件

**接班與邊界。** BASE 8a3e32193afbeacb914ac20b743c5511453a8752（前班已推送公開研究支線），origin/main仍457beea、未合併。新支線 dot/i1-continuation-20261229，ES912 原倉庫內既有隔離工作樹 workspace/local-archive-20261228/worktrees/GENESIS-dot-i1-continuation-20261229。使用者授權續研，根先鎖本段工程題並獨立批准；舊主線、runtime、私有工作樹、D2–D6/X2原件不動。只此研究目錄，無正式世界、F2/F3、J2、IPC、開庫、實機、主評、新根或確認集。前班已有40.00 CPU秒，整班7200秒帳不重置。AL-1.4/MAB-1.1與[I1_AUTHORITY](../../docs/I1_AUTHORITY.md) L34–36,51,80–83 的唯一受信監督、回合識別只供傳輸、不自證回滾/權限/唯一交易原則沿用，未啟用其任何正式許可。只證人工工程契約，不能將單元測試稱 D5實際收益、I1或意識。

## T0 預登：最小契約，不增加個體的全域資訊

[前班 D5 的限制](../i1_private_return/README.md)：漏過一個外界同槽相反輪代後，實際新 offer 與舊 (slot,gen) 可有完全相同可見位元，D4 reader 拒同代；只加寬外界序號容易洩漏漏題數。零剩餘期限 L 也不可偽裝成正期限。D4 已付但 C 或 timeout 通知丟失，waiting 不放行 R/E、新Q或N；C 內存先更新再輸出 P 亦無法自證外部收齊。不得透過重付、重編輪代、重置或收到 Y 後補發 ticket 解決。

- 擬用 **本地一次性 ticket book**：只有受信監督實際醒後確認合法且全新、一次性的 offer，才由本人本地接納層分配票號。有限會話最多18次新接納、16bit次號不重發不wrap；耗盡硬拒，未醒/拒絕不增號；同時最多2本地 pending。票綁不向認知解讀的本地session/slot/seq、實際選源。跨slot/session/錯號均拒。session身份由受信入口先綁、不得從外來偽造資料自證；若重啟/rollback重用會話／ticket 或 gateway假冒新offer，兩者不可辨，仍HOLD。未開合法offer時不得發 ticket。
- 狀態：Offered→Paid→Issued(P)→Acked→本人到期 R/E 結槽；費只一次，已嘗試不退。未付取消可閉槽，仍不重用；付後可信取消或可信截止終止可明確出未知P並按同 ticket 定稿，不能以丟通知自動重付、未確認終止照舊HOLD。C只接相付票/源、合法 value bit 或 refused/timeout/cancel no value，C重送/晚值拒；監督**確實收齊完整 P** 才發一次 ACK；內存 Issued 不等於外部收到。無ACK禁止後果、下一問、重付或隱式清空。Acked後只在可信到期接自己 R 或 E，值與本人 Y 配才產生 grade；無值/缺測/取消只關槽不造負票。原子拒任何畸形、錯源、錯槽/session、重複及第三pending，拒絕前後合約狀態與認知 bytes 不變。若仍有一筆未付款/未確認 P，不交新的或舊到期事件，封閉/HOLD，不冒充任務順利。
- 時序由**受信仿真入口**在醒後驗真 open≤now≤deadline（inclusive），now<due；只向本地 book 送合法相對 lease0/1/2。零 lease必須事前確定同槽同步 query 契約可用，不能保證未來結果，先 Q/支付→真正同槽且 delivery≤deadline 且<due才送 value，再確實收齊 P/ACK。若無同步契約、不含等號、now越截止或本人結果已到不接納不收費；及時實際嘗試但晚值/無值，以受信已確認 no-response cutoff同票終止未知且費1，晚值不得補付或用 Y 重答。若 gateway 無可信截止/終止證據不發 timeout/ACK；native無真時鐘，不能自證期限、freshness或提交。所有真時槽、due、外界slot/gen、miss數與潛在未選資訊只在受信 fixture，不送策略。
- 不複製原 D4 reader；採 D6 已用的固定版 C++ 重用方式，單一隔離 test TU include 前班 d4_reader.cpp（固定 SHA256 4f7054525ddb721dc55e859a56ad88600ebb6764f50f8eef0bf50ca2ea6be0ad，改名原main不呼叫），只直接調 State(Short)、choose、posterior、learn 既定純演算法。小 book/glue 不用原 opened/world tag，transport ticket/session/lease 絕不作認知特徵；用不同 ticket/session、額外未付取消造成不同號碼但相同合法回饋，驗 native hard選源、概率與模型狀態相同。實際 C++ State、Book及合計<=256 B（原子副本另分報且合計亦<=256），未建一般保存系統；同版D4 CLI、舊測與正式runtime未整合、未驗新程序重啟或可信pin。只從單元 test驗直接演算法行為，不宣稱新方法。
- **預登工程正反例**：手造同槽1-bit ABA舊/新offer同觀測的反例；漏掉外界機會不發本地票、可信接納新者另票、舊 C/R/E 不得更新。兩pending合法亂序結束，第三拒；錯token/slot/session/選源、未付 C/R、重複付/ACK/C/R/E、P未ACK時R/Q拒、取消前後費不重；丟C後可信終止未知、晚值拒，未確證終止或未確收P時HOLD；無值/缺測不grade。零lease合法同步、跨deadline/結果先到/非同步/排他deadline拒、及時試問但實際逾時只未知不退費。回合耗盡以小固定會話18票驗硬拒、已關票不回收。不同本地票相同語意證據保持模型輸出/狀態、拒前後快照精確一致。不可辨、不可信 gateway/外部付費/半筆實際stdout/任意回放/持久回滾只留紙上反例，**不**自簽真實通訊、外部支付或交易整合。若必須改正式 reader 或無法保界限，停止。
- **不重跑 D5**。原 D5 三時計漏失分類 L+T＝timer1312、event576、hybrid368/6144；在固定前班clock/wake、即使理想全部修復，本來N+D仍至少3008、1832、2328。這是原分類的直接樂觀局部上界、非修復實測；任何新接納會改後續私史與slot狀態，不能保證等品質、原 clock 因果或省電。這班不把可少幾次拒絕當持續成本完成。
- 工作僅單核 C++17，一次編譯與一次小 test，無額外資料或外部服務。預登合計CPU≤30s，觀測峰RSS≤128MiB，prlimit address256MiB（完整 include 固定D4程式需編譯器空間）；每輸出≤1MiB、暫存≤8MiB、只本研究目錄。超任何限制明停、記失敗，不用剩餘預算另造情境。先預登提交，再 header/test提交，再一次驗證與原結果提交，push本支線且ls-remote核對，完成交回根覆核。

### T0 結果：在受信接入前提下局部契約工程通過；實際 provenance/HOLD 仍缺

預登 3c8e874；原碼 302155c；首次編譯前的靜態修正 5fd56fe 分開 native 原子拒絕與監督時間拒絕，補一個真 mismatch 與未定稿舊回條阻擋控制（未執行先版、不重跑或改假說）。只單次 C++17 小單元，無新個體學習／新試件分布，手造時序與受信見證不是 D2–D6 的獨立新根。原 [t0_unit.txt](t0_unit.txt) 419 B，SHA256 ea94d54ab7d28267d103d7de9764baf74ad719c77befbf7eac96f6fab658eef2。

- 原生 Book 固定20 B（本地會話、下一次序、累積本地費、2 slots及相位/選源/有無值/回覆種類/相對lease），搭配**未改既有 D4 State 38 B**，實際合計58 B，含完整原子工作副本116 B。只直接重用 D4 的 choose/posterior/learn，小型 test glue 不呼叫舊main、舊 opened/world tag、舊資料或 runtime。compile前 D4 源 SHA 與預登完全相同。Ticket 的序號只在受信合法接納才遞增，認知只見語意證據。
- 單元共 **45 次原生拒絕**逐次比較 Book 與 model bytes 完全不變、**11 次仿真受信入口／timing 邊界拒絕**（與 native 拒分開）、**7 次真正配對的人為本人grade**（含一個合法 mismatch；都只是課本式單元控制、不是新生物的自主學習）。漏掉的合法外界機會不改本地狀態也不發ticket，新合法接納另票、同原世界槽與輪代而真舊票重放被拒、第三pending拒、雙pending亂序回條只按實際到達一次更新，跨session/slot及錯源皆拒；18次有限接納耗盡硬停、不重用票。未付取消不收費，付後取消/無回覆仍費1且零grade，缺測 E 不是負票。
- **支付與定稿分開。** 在一個已付無 C 的手造控制，未確證截止/終止時保持原狀、新 Q/再付/本人的 R/E/提前 ACK 拒；只有受信fixture確認到期且本人 Y 未到，才由相同 ticket 結成未知P，完整收件的仿真 ACK 後才接本人回條，不學缺值、不退已付費；延遲原位元拒。C 已發P但未 ACK 的半交付狀態同樣封閉，直到可信收件才繼續。此是直接函式相位控制：沒有真 stdout 截斷、真付款、真授權 token、程序崩潰、活IPC或真實持久帳本。
- **時間控制。** 真 open/deadline/due 與 query/delivery 時點只在受信仿真 Timing；醒後合格才送相對lease。inclusive 剩0且同槽同步能力存在、Y尚未到：合法同槽付費取1位得到P，先ACK再接真正到期本人結果；排他截止、無同步、now>deadline、now>=due、未開、未醒、重複權威 offer均不接納。即使已付0-lease，實際晚值也不能給認知補答，只能由可信截止證據結未知且保留費1；若Y先於paid回覆可及，本試件不假裝時間倒流。原D4 CLI仍只支援1/2，這個結果**未**改或驗正式 D4/D5 接口、新clock/資源/實測延遲。
- **傳輸身份不進模型之局部互操作**：不同本地session與因額外未付取消而不同本地票號，合法語意回條相同，兩次硬選源、p(Y=1)、model bytes 逐一一致。原D4讀出首回覆p=9/16、已始見本人可信match一次後p=41/72的等式直接對照；雙pending的合法亂序真match/mismatch以原D4 learn按收到順序核對，完全一致。無受限資料或新模型，可保留為原生介面證據而非方法升級。
- **必要限制（另一原生 Dot 與根獨立靜態覆核一致）**：Timing、query_at、delivery_at、due與仿真一次性offer witness 是受信 fixture 的外部事實，Book只保存相對lease，不將本地 ticket 綁到實測真時鐘、權威世界狀態或支付交易；沒有驗 gateway 實際 freshness、送了哪份P、付款是否真的完成、交付順序或唯讀對帳。ACK只驗本地票與相位、不驗P內容摘要，錯配/不可信監督仍能對合法相位偽造入件。session需可信分配、程序身份/本地計數回滾或重設會重用票，整個本地 book不能自證跨程序去重、任意長回放或真交易安全。若外部未確實收到P、未確定終止或實際費用未知，正式使用仍須封閉/HOLD，不能讓本地快照冒充外部證據。紙上同觀測新舊 offer 不可辨仍成立；這是受信單次入口處理缺口的最小隔離狀態機，不是完整可信入口、真實期限、ACK內容及費用交付整合；參考 I1_AUTHORITY L34–36/51/80–83 但不實作其授權/交易/IPC。後段如欲補信任契約，須另案預登可信監督實際接點，不塞更多真時鐘/身份進actor。
- **對 D5 不外推。** 原分類 L+T 的樂觀局部上界 timer1312/event576/hybrid368，若全修也仍有 N+D至少3008/1832/2328 漏失（各6144題）；不是新實測服務改善，任何改動也會改後續私史與排程行為。D4主動方法、D5同品質/同費及整機能耗、D6自我校準、First Mind、I2與主線仍未驗通過；不重跑D5或正式世界。最強下一步不是在actor內加入可讀全域ID，而是主控決定是否存在真合法受信一次性入口及完整P/費/本人回條交付證據，獨立審查後才可另准最小接入。若只能假造或復用舊未准根則HOLD。

**命令與費用**（ES912 GCC9.4，直接 C++17，無外部服務／依賴安裝／資料／GPU）：

    sha256sum research/i1_private_return/d4_reader.cpp
    mkdir research/i1_receipt_continuation/.t0_tmp
    /usr/bin/time -f 'T0 compile user=%U sys=%S wall=%e maxRSS_KiB=%M exit=%x' taskset -c 0 prlimit --cpu=15 --as=268435456 --fsize=1048576 --core=0 -- timeout 20s g++ -std=c++17 -Wall -Wextra -Werror -pedantic -O2 research/i1_receipt_continuation/ticket_gate_test.cpp -o research/i1_receipt_continuation/.t0_tmp/test
    /usr/bin/time -f 'T0 unit user=%U sys=%S wall=%e maxRSS_KiB=%M exit=%x' taskset -c 0 prlimit --cpu=5 --as=268435456 --fsize=1048576 --core=0 -- timeout 10s research/i1_receipt_continuation/.t0_tmp/test

單次編譯 user/sys1.28/.06s、wall1.34s、maxRSS117364 KiB、exit0，binary70008 B；一次原生單元執行 user/sys/wall顯示0.00s、maxRSS3616 KiB、exit0（顯示精度，並非零CPU物理成本）。T0量測1.34 CPU秒、峰RSS117364 KiB低於128MiB，觀測專屬暫存74104 B（另原輸出419 B），未安裝、未重試、未計 Git/操作及人工審閱，無整機能耗聲稱。前班40.00 + T0 1.34 = 已量測41.34 CPU秒（整班至少剩的帳面額7158.66秒，不因余額重跑）。header SHA256 bde7f2efb724c248615df0b5927ac2315f26aefe67a8985c168e92a4aa3d975f，test SHA256 630cb71a19472eb9d96809c058c0fa84a2772a4158a0e87e66d011b43b93a40a；前班D4 SHA固定4f7054525ddb721dc55e859a56ad88600ebb6764f50f8eef0bf50ca2ea6be0ad。原輸出一次產生且拒覆寫，暫存二進位自清。主控應先核提交/原碼/原件與反證層級，不重新執行歷史資料；此段回退點8a3e321，前班獨立支線既有原件不改。停止寫入交根獨立覆核，不並行另起試驗。

## T1 預登｜固定票據時間與完整定稿接收見證（不啟用真權威）

根獨立收件後接續 T0 `bf2587ae94e790cd7580f657539b6ad615bc9855`，整班前耗有記時41.34 CPU s。T0 已明列 Book 與 Timing 不互綁、ACK 不驗實收 P；本段只補這兩個**局部可擊穿的具體契約**。重用固定 `ticket_gate.hpp`（SHA bde7f2efb724c248615df0b5927ac2315f26aefe67a8985c168e92a4aa3d975f）與前班 D4 純函式（SHA 4f7054525ddb721dc55e859a56ad88600ebb6764f50f8eef0bf50ca2ea6be0ad）；不更改 T0、D2–D6、正式 reader/runtime 或任何主線文件。不是新自主學習、資料關卡、真IPC、實驗付費、實測時鐘、真世界／F2/P1/J2 或持久回滾；不重跑 T0完整矩陣及 D5舊序列。僅新增本目錄單一小 C++17 互操作工程試件及結果。

- 先以兩個有限**舊接口穿透正控**確認問題存在：(a) A 已付票 deadline1/due5，t2 已晚，本來應拒；替換成另一寬窗 B deadline2 的 `value_at` 就通過，舊 Book.issue(A)、ack(A)、finish(A) 產生 grade。(b) 舊 Book 的 `ack(ticket)` 對實際未收到完整正確 P（例如同票錯位元/截尾，或已逾期）無內容與時間參數；若信任錯誤入口，它仍可 ack+grade。只直接調既有 Book/Timing，不新建世界、不再執行 T0 其他負控。兩者是舊局部API對受信入口的依賴而非已發生外部攻擊。
- 最小可信傳輸 adapter：本地稽核時計由受信 fixture 的 `advance(now)` 單調推進（有限整數0..65534，超界/回退拒），不用不可信來件時間戳，也不向 choose/posterior/learn 提供時鐘、票號、session、漏題與全域訊號。可信醒後一次性 Offer 見證，實際 admission 時將票+原開啟/截止/due、inclusive/sync及當前cut pin；實付 debit 再驗同原合法窗、記實際付款cut且只一次。之後 C/ACK/R/E 只收票及當前受信時計（無替換 Timing/query_at 參數）；至多2 pending，Book 原會話至多18接納/不重用、此為獨立工程上限，D4/D6任務16/8配額仍需原監督負責。外部一次性 offer freshness、來源/回條內容真實、付費及時計信任仍是明示假設，不能靠 Book 自證；不另建通用ledger/身份認證。
- 有效 C 只在原付款後、原截止窗內且在自身結果可用前；inclusive lease0 必須預先同步能力並同槽完成 Q/debit/C/完整P ACK，不能將下槽遲到視為同cut；早拒/可信取消可在原合法窗內發未知，不能grade。若無合法C，僅可信確認截止後且<due 的 no-value timeout 可一次發未知 settlement，費1不退，非準時有效答覆；未確認不造結算、late C不重問。已形成有效 P 但完整ACK遺失/錯配/遲到，原 P 保持未確認；不可改寫未知、重發或重扣。有效 P 及及時無值完整收件 ACK 必須依原 deadline（inclusive含等、exclusive嚴小於）且<due；已付行政 timeout 之未知P只需可信結算後且<due收到、不算有效服務。時計是獨立合法事件；畸形／不可信來件的原子拒絕不改 accepted bytes，但可信時鐘不回退，逾期後不能以 backdated 偽造 ACK。到 due 時未 ACK 或另有未結 query 使合法舊回條不能交，或逾 due 仍有未結，latch HOLD，費保留、無補答/再配對。
- P 一次形成固定16-byte canonical frame：session(u16 LE)、sequence(u16 LE)、slot、選源、reply kind、hard（未知2/0/1）、IEEE754 binary64 probability bits little-endian；傳輸 ACK 必須有受信接收完成見證、完整長度與全部內容恰匹配（含票），不是用本機形成 P 冒充外部實收；錯hard/p/kind/source、異票/half-frame/long-frame、無完整見證、重複及晚 ACK 原子拒，同票同 phase 不足。ACK 後本人 R/E 僅在原 pin due，無合法有效 bit/缺測不grade，僅以 Book grade 調原 D4 `learn`，原 live learning不重跑。原子副本及完整合約狀態明列；固定2筆傳輸記錄與個體 Book/State 分帳，兩者+暫存力求<=256B；超個體128B（含原子<=256）的私史邊界即停止，不把額外傳輸狀態當可讀記憶。有限時計範圍與IEEE754約束只供此 fixture。
- 正負例：兩個舊穿透；(1) A 原窗口 pin 後即使外部物件換窗/新時間也不准 late C，可信deadline unknown 終止、late bit拒；(2) 真零期限同槽確認正例；另過期、排他、非同步、結果先到；(3) 同票錯P/半筆/無收件見證/異票/重複/late ACK 及時計回退，無ACK到due HOLD且不可重寫；(4) 可信 cutoff未確認拒、已付未知行政閉槽、late C與費保持；(5) 兩個不同due並存，借另一票窗口完成、提前R拒，合法亂序完成依D4 grade更新，其他未ACK時較早到期封閉。不得把測試輸入當自然 observation；足以擊穿/拒絕即可，無新政策矩陣。原子拒前後 Book/私史/傳輸 accepted bytes 逐項一致，可信 clock/HOLD推進另記。若須認證真外部時計、世界效果、半筆stdout實際傳輸或真付款才能證明，結論仍HOLD，不擴成一般IPC、正式交易或第三套保存點。
- 僅單核、一次 C++17編譯及一次小型工程測試；CPU合計≤30s、執行RSS≤128MiB（含固定 D4 TU與新增有限 fixture 的編譯RSS事前上限256MiB，非全班上限放寬）、prlimit address384MiB、單輸出≤1MiB、專屬暫存≤8MiB；無GPU/外部服務/資料/套件。實作前凍結本頁，先預登→程式→單次驗證→原件/結果分段提交及核對遠端。只讀原件可核算，不重跑舊批、不為餘額開新工程族；若接口不能實質拒上述穿透則只交負例。

### T1 結果｜原視窗、實付 cut 與完整 P 相符才可在本地接收

**局部工程收件候選、到此停損。** 預登 `35cd0cd` → C++ `0920cf7` → 自檢失敗與合法寬窗修正 `79c675f`。首次主評 exit1，不掩蓋：替換用 fixture 從 cut0 設 deadline3，違反已鎖定 T0 lease≤2，因而在「替代寬窗」自身檢查失敗，未到待判定的新門檻。保存 [第一次空stdout](t1_attempt1_stdout.txt) 及[實際工具stderr/退出及費用抄錄](t1_attempt1.txt)。按根覆核，只將測試替代窗口的 deadline3 改為原預登合法 deadline2（原票deadline1、t2必晚不變），先提交再重編及執行一次；Gate、判準、舊D4 learner、其他 fixture、資料及原件均未變，修正版 exit0。

**兩個具體舊接口穿透已確認，並非真實外部攻擊。** 舊 `Book/Timing` 只受任意外層 Timing：對 A 票（原deadline1、due5）的 t2 value，A 的檢查拒絕但換 B 寬窗（deadline2）檢查通過，舊 Book.issue(A)、ack(A)、finish(A) 產生 grade。另一舊零期限票（admit/query/C在t5、deadline5、due8）即使 fixture 的接收 P 內容錯、長度15而非16且時間t6已晚，舊 ack 只有 Ticket 參數並不檢查上述資料，仍能 ACK/grade。這證明舊分離API的信任假設不足以自證完整交付；沒有聲稱真 gateway 曾遭攻擊或已扣真實資源。

| 已固定的局部正反例 | 實際收件 |
|---|---|
| 對 A 票外部 Timing 物件換成其他截止/due | 已綁原票原窗，t2 value 原子拒；可信確認無回覆據原deadline結唯一行政未知P，費1保留；無提前R、無晚值、無錯誤grade |
| Inclusive lease0 + 同cut query/debit/value/完整ACK | 成功，首個 P 的完整 canonical frame 精確對應 9/16；非同步、排他、未醒及結果先到均拒；合法自身回條到原due才學 |
| 同票錯P hard／概率／kind/選源、half/long frame、無真實完整接收旗標、錯session、重複ACK/借另一票frame | 原子拒絕；任何 P 內容差異不得視為已確認，亦不因內存已形成P而給回條 |
| 已過原截止的 P 仍無完整ACK、回送舊時點 | 真時計已單調推進不回退；錯／晚ACK、重發P未知、重扣或再問均拒；到due封閉HOLD，無grade不退款 |
| 不同兩原窗票、不同due、合法亂序到期 | 借他票due/提前R拒，先關較早合法回條、再關另一票，與原D4依合法收到順序學習相同；較早已 ACK 票到due而另一票仍未結時直接HOLD，禁止事後補交 |
| 實付cut晚於原窗、時鐘負值/溢位、超有限會話窗 | 原子拒；未付款可合法退休該票，不能用重開消失費或新票冒充來源 |

小型原生測試有 **2 個 T0 分離接口穿透、42 個 T1 原子拒絕、3 個預期 latched HOLD、3 個合法本人 grade**。唯一可信 unknown timeout 在原截止之外、本人結果之前行政完成收件，仍是已付失敗/未知而非準時有效服務，未更新 learner。有效P而錯/失 ACK 時保留原 P，不另形成第二個定稿。任何時鐘推進是獨立可信事件，原子拒絕比對的是當下已接納的 Book、model、固定transport及當前時計/HOLD，不會為了拒包撤銷現時點。T1的早拒／可信取消窗口沿同一 timely value guard/原 Book，這次沒有另跑 Refused/Cancelled 的完整正例矩陣；T0 既有證物仍獨立限定，不冒稱全種外部交付驗證。

**容量與限制（根、另位原生 Dot 靜態反方無必停問題）。** 直接重用原20 B Book及38 B D4 State（合58 B），只新增固定2個32 B timing/phase/16-byte規範P witness（64 B，規範frame已含其中，不重複計）；session/本地受信有限時計/HOLD及對齊等6 B，使整個 isolated gateway 128 B、原子工作副本合計256 B（編譯期硬界）。沒有可讀歷史外存；函式臨時值、測試比較字串、送出的 frame 與程序開銷另列RSS，並不冒稱整個OS只使用256 B。Transport只給確定的合法來源配對正反 evidence，時間、票/session、截止、對照與其他未查資訊均不送入 D4 choose/posterior/learn。原名義18次 local admission 工程上界仍不能當成 D4/D6 任務16/8費的正式總額；未驗重啟及真實CLOCK／延遲／交易。

**最強不可替代反例仍在信任邊界。** `TrustedOffer.consumed` 只綁每個物件；外部把同一事件複製成另一 `TrustedOffer` 或虛構 fresh identity，可向新票再次發放，無法由本機可見資料判別。同 session 重新建 Gateway 或回滾也會讓 ticket/time 重用；所謂完整接收旗標、單調時點、有效費及本人 Y 來源若由不可信外層偽造，也可能在所有有限本地條件上相符。測試用本機返回的精確 P frame 構造接收見證，只驗**受信輸入條件成立時**的匹配、時序及拒絕規約，不是實際外部交付、真 ACK、付款、身份認證、真時點、故障後 custody 或 durable checkpoint 證據。固定時間域0..65534、IEEE754及同槽同步是隔離試件契約，非通用實機時間。沒有可信來源身份，不另加 offer-id ledger 或假造外部交易/IPC/時鐘以自證。本地工程T0/T1不能填補D1/F2外部真實完整 commit/正常返回/獨立費用、D4主動學習或D5同品質成本及D6 R負例；正式 I1/I2、P1/J2等仍HOLD。

**原始收據與費用。** [t1_result.txt](t1_result.txt) 566 B，SHA256 `a9f21077f5e1024ef80bcdbdd58e8053495a6f7029c12a2e66e3eb02d46644a7`；固定 `witness_binding_test.cpp` SHA256 `772ed2d80adce68d06403501d685314ea512306b8591da3b12d1ca1932c862ed`；失敗記錄 `t1_attempt1.txt` SHA256 `0a9b88fccfea31dd76ce272edf27d04c369538becbfa5d1eb27955cc4a0e029d`、原空stdout e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855。T0 header 與D4源碼固定SHA仍同預登，沒有引用或重跑舊 actor/資料。單核ES912、GCC9.4與標準C++17；執行一次錯版fixture及一次已提交單欄修正版，沒有重跑舊批、不開新認知機制。命令為：

    mkdir research/i1_receipt_continuation/.t1_tmp
    /usr/bin/time -f 'T1 compile user=%U sys=%S wall=%e maxRSS_KiB=%M exit=%x' taskset -c 0 prlimit --cpu=15 --as=402653184 --fsize=1048576 --core=0 -- timeout 20s g++ -std=c++17 -Wall -Wextra -Werror -pedantic -O2 research/i1_receipt_continuation/witness_binding_test.cpp -o research/i1_receipt_continuation/.t1_tmp/test
    /usr/bin/time -f 'T1 unit user=%U sys=%S wall=%e maxRSS_KiB=%M exit=%x' taskset -c 0 prlimit --cpu=5 --as=402653184 --fsize=1048576 --core=0 -- timeout 10s research/i1_receipt_continuation/.t1_tmp/test
    # 0920cf7為失敗版；79c675f修正後同命令用test2及不覆寫的t1_result.txt保留正式工程輸出。

首編user/sys1.36/.11、wall1.47s、RSS134872KiB、exit0；首單元user/sys/wall0.00（顯示精度）、RSS3500KiB、**exit1**；修正後編譯user/sys1.39/.09、wall1.48s、RSS135100KiB、exit0；修正版單元user/sys/wall0.00、RSS3556KiB、exit0。全段已量測2.95 CPU秒、最大觀測RSS135100KiB（低於事前編譯256MiB限；執行峰低於128MiB）；專屬暫存峰154048 B（兩版二進位，另566B成功與失敗小收據，不含歷史檔案），低於8MiB；讀／Git等管理與審核未作精密整機計量，不安裝、不下載、不GPU或第二主機。整班累計記時41.34+2.95=**44.29 CPU秒**，帳面餘7155.71秒，不可按人乘增或為耗滿而擴張。原成功 stdout 不覆寫、首敗收據保留，未再跑成功二進位。

**交班與家族停損。** 這一輪 T0/T1 只排除了兩個受信前提下的局部工程可見穿透，不改前班結論。修補輪代/lease0/定稿匹配並不證自然自主認知、真實服務性能或同品質節能，不重跑D5。本家族停止新增人工 gate；下一個真正決策須由另准 F2 完整可信母線交付/獨立成本及合法切點，或由真合法來源新增可識別的自然需求及本人回饋證明，或者根獨立判定其他不重複的實質缺口；不從本fixture自簽正式通過、不開舊封存世界、不增加正式權威。僅本目錄新證物及README、獨立研究支線分段commit/push；交回根核對 HEAD/遠端及舊分支不變，非主線採納。

## 續研支線正式交回｜只收兩項隔離工程候選，不啟下一人工 gate

Base `8a3e32193afbeacb914ac20b743c5511453a8752`，續研支線 `dot/i1-continuation-20261229`；T0 預登3c8e874、程式302155c、分類/反例修正5fd56fe、結案 `bf2587ae94e790cd7580f657539b6ad615bc9855`（[t0_unit.txt](t0_unit.txt)，SHA256 ea94d54ab7d28267d103d7de9764baf74ad719c77befbf7eac96f6fab658eef2）：45原生原子拒＋11受信時間/准入拒、7合法grade，20B Book＋38B State，原子116B。T1 預登35cd0cd、程式0920cf7、失敗fixture修正79c675f、結果 `a341e9fa4ff27698c4805f4e1ea72dc3147a02ca`（[t1_result.txt](t1_result.txt)，SHA256 a9f21077f5e1024ef80bcdbdd58e8053495a6f7029c12a2e66e3eb02d46644a7；首失敗抄錄/空stdout另保存）兩T0分離API穿透、42原子拒、3預期HOLD、3合法grade；128B含transport，原子256B為本隔離實作，不是整機／正式runtime。已獨立覆核的限制：相等的離散時間 stamp 可以多次讀取，fixture 將它約定為同一同步 cut 並依程序次序；不證實體最小時槽內 subphase、實測送達/ACK/付款或跨程序/整庫rollback。Clock本身不認證來源，亦無跨會話唯一身份與外部交易 custody。兩段實際新增量測 T0 1.34 + T1 2.95=4.29 CPU秒；含前班整班44.29秒，不耗盡即造第三人工接口。

在交回本段之前，以 `git diff --check 8a3e321...HEAD` 與差異核對：T0/T1 共8檔、867行新增，全部在 research/i1_receipt_continuation/，既有D2–D6證物、runtime、主線不動，暫存2進程二進位已清。遠端 `refs/heads/main=457beea838c33975fde96de752dfb9693c8d16e6`、`refs/heads/dot/i1-private-return=8a3e32193afbeacb914ac20b743c5511453a8752`，原 /home/6T_HDD/GENESIS_Model 仍 `dot/continuous-research-20261223 @ 8e91f31b54e2749b456e615b2ac1180e993b0f2d`、乾淨。續研支線最後提交後另由 git rev-parse/ls-remote 核對，不寫自引 SHA。不強推、不合併、不碰主線或其他工作樹。

**下一個能改變裁決的外部證據不是更多本地 ACK fixture。** 主控若另行合法放行 F2，須先取得可信新 W 母線真實雙人存活 pending 切點，源端 Session.step 正常返回、完整最後 return+A/B 全被獨立收件、可信鏈/切點摘要、外部獨立逐項計費及失敗分母，且固定母線/還原入口、只走同動作一次的原限制；不得由本地 ticket/ACK、自述或人工存檔推定存在。若未取得此授權/custody，維持F2 HOLD；F3另准，且須有第二次自然合法選擇才能研究修正。T0/T1 局部接收候選不代表 F2、P1/J2、I1-M/C/R、First Mind、I2或正式因果能力通過，**本人工接口族到此停止，不另造T2**。新主線變更須根及正式權威獨立審查。
