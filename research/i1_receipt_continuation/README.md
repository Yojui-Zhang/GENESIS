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
