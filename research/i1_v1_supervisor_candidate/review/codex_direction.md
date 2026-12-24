# GENESIS｜A–C 隔離實庫研究方向裁決

**裁決：維持 HOLD。同意下一階段準備一個真正使用既有 C02 權威路徑的研究主管候選，反對繼續增加純型別矩陣，也反對目前直接開庫。**

下一個有決策價值的成果，是能完整表達 A–C 固定程序、權限來源、實例生命週期、唯讀見證及退出條件的研究 TU。先審查其實際程式路徑，再由有權發起人及主控分別完成授權與准入。

本裁決僅依所附原文。未查閱其他源碼、未呼叫工具、未修改檔案、未編譯、未執行或核准任何實驗。

---

## 一、先確定現有證據邊界

| 項目 | 已可收件 | 尚不能主張 |
|---|---|---|
| DIR01 | 6 lease／7 mkdir、14/14，可信單程序下空目錄觀測切點 | 排除同 UID、root、ABA、mount 替換或 SQLite path-open 競爭 |
| CLOSE01 新版 | 3 TU、35 assertions 語法通過，候選有明確 close 狀態語義 | 實際 SQLite close、所有失敗分支、資源完全釋放 |
| C02 修正版 | `2e2e70e` 的 opaque permit、Fresh、唯一 submit、原鍵唯讀及完整性失效封閉設計 | 真正主管、真批准、實際 ACL、活實例及提交結果 |
| 原 A–C | 固定問題、參數、logical digest 與驗收條件 | 任何實庫通過案例 |

尤其須保留以下區別：

- `CommittedNewRow` 僅表示原提交流程正常完成並返回。
- `ConfirmedOriginalRecord` 僅表示同一可信實例的已驗快照存在原規範列。
- `Unknown` 不得推論未提交。
- `sqlite3_close == SQLITE_OK` 僅證該原 handle 已關閉，不能推出目錄安全、提交持久性或所有外部連線均不存在。

目前沒有提供 DIR01、CLOSE01 與 C02 合成後的完整源碼及凍結 SHA，因此不能宣稱三者已可直接組合編譯。

## 二、最小研究入口

### 建議只增加一個研究 TU

建議位置為 `research/i1_v1_admission/v1_control_supervisor.cpp`，名稱為本次設計建議。

該 TU 在 C02 已有的正確 namespace 中，**完成原先前宣告的 `V1ControlSupervisor` 定義**，由隔離研究目標獨立編譯，與正式 runtime、legacy CLI、Broker 分離。

不需要第二種主管、第二套 permit 或一般化授權框架。

```text
有權發起人明示批准指定 freeze 與固定 scope
    ↓
主控獨立核對 freeze、環境、研究入口及准入條件
    ↓
受信啟動唯一研究主管
    ↓
DIR01 受控目錄生命週期
    ↓
V1ControlSupervisor 私下發行一次性 ManagementPermit
    ↓
C02 原 createFresh → 原 World / Db / sqlite3*
    ↓
固定 A、B、C 程序
    ↓
封寫、撤讀、checked close、保存目錄及證據
```

### 入口約束

- 固定研究程序，不接受外部 path、cfg、request、key、SQL、pin 或故障參數。
- 不提供 `--authorized`、環境變數批准、外部 nonce、普通 caller 傳入的 `bool`。
- 不允許單靠執行檔存在、編譯成功、使用者身分或 `main()` 被呼叫便推定有權。
- 不使用 legacy `World::create`、path reopen、`Fresh::take()`、Broker、AxialSource、Probe 或 IntentWire。
- 固定目錄位置由批准範圍及主控核實，個別新建目錄只能由受信主管生成。
- 管理寫入權與管理查詢權分別核准，兩者均由主管在實際受信啟動上下文內執行。

**授權是外部治理事實。** C++ 的 private constructor 與 friend 只能限制正常程式接點，不能證明發起人已批准，也不能抵抗可自行修改或重新編譯研究程式的人。

若現有執行環境無法提供這項受信啟動控制，我反對建立可直接自行發 permit 的獨立可執行入口。可以先編譯主管的真程序本體，保留尚未接通的啟動邊界。

## 三、最少必要私有接點

依 C02 原文，建議先核對現有 private access，再決定差異。以下為功能需求，並非聲稱現行程式已有這些函式。

| 功能 | 裁決 | 最小範圍 |
|---|---|---|
| permit 發行 | **沿用** | 完成既有 `V1ControlSupervisor`，使用既有 private ctor 與消耗規則 |
| 建根與 C/R | **沿用** | 原 `createFresh`、`advance`、`revokeSensor` |
| 原鍵查詢及撤讀 | **沿用並收斂共用讀取實作** | `inquireOriginal()`、既有撤權及封閉 |
| 同快照 census/head/original | **必要補足** | 一條主管專用、固定輸出的唯讀見證 |
| 兩個真實例的 foreign-pin 拒絕 | **必要補足** | 兩個活 Fresh 之間的固定內部比對及拒絕見證 |
| stale 發生階段及 rollback | **C 必要補足** | 原 `submitImpl`／原 Tx 內的最小控制回條 |
| checked close | **沿用 CLOSE01 候選** | 保留既定四種結果與原 handle 所有權語義 |
| 連線生命週期 | **必要核對** | 主管可取得有限的原連線連續性及 open/close 計數證據 |

我建議把新增能力控制在 **兩個專用觀測接點、一項原交易回條補強**。連線及 close 證據盡量直接使用既有候選。

### 1. 同快照唯讀見證

可概念性命名為 `controlWitness()`，僅供主管內部使用。

應沿用 C02 原 read verify 邊界，不再包第二個讀交易，也不另外實作驗鏈器。

一次成功讀取須能支持：

- 原實例 pin、主管所有權及管理 read scope。
- manifest、固定 cfg、legacy history/fence。
- 原始 storage type、64-bit 範圍、canonical key 唯一性及既有 replay。
- 完整已驗列數、root digest、head id／digest。
- 固定預期前綴的規範 request、state、event、id、parent、digest 核對。
- 若有封存 original，核其原鍵是否存在、原文是否一致及對應收據。
- 所有 statement finalize、checked read finish 成功及連線回到有效狀態。

對主管只交出必要的固定摘要、計數、比對結果與狀態，不交出完整 rows、World、Db、raw handle 或任意查詢能力。

核對可以使用同一次已驗 snapshot 所取得的封閉資料，在 read finish 後完成純比對。不得再讀另一時點的 head 拼成共同證據。

若目前 `inquireOriginal()` 僅輸出判別，最小改法是讓它和主管見證共用一條私有讀取實作。

**禁止**先呼叫一次 `verify()`，再另呼一次 `inquireOriginal()`，最後將兩次結果宣稱為同一 snapshot。

### 2. 真 foreign-pin 見證

A 要求兩個真實例的鑑別，只有摘要相等及 nonce 不同仍不足以證明拒絕接點有效。

建議由主管持有兩個真 Fresh，透過固定私有接點：

1. 核對兩個都是各自成功新建、仍活且通過原驗證的實例。
2. 比對兩者 logical root 相同，內部 pin 相異。
3. 將另一個真實例的綁定交由既有實例核對邏輯判別。
4. 記錄 foreign binding 被拒，且沒有進入受保護的使用或披露路徑。

不公開 pin 值、不讓 caller 傳任意 pin、不簽發測試 token、不新增可替換綁定的 setter。

若既有核對失敗會造成永久封閉，將此負控安排在 A 最後一次有效觀測之後，直接進 checked close。不得為了繼續試驗而清除 poison。

### 3. C 的交易階段回條

C02 現行 stale 呼叫對外只有 `Unknown`。這項限制應保留。

但 C 的研究主管需要額外證據才能判定原驗收要求的拒絕與 Δ0。最小補強應置於原交易流程，記錄：

- BEGIN 原 rc 及成功進入原寫交易。
- 鎖內完成既有驗鏈、owner、pin、scope 核對。
- 已查明本鍵為新鍵。
- 實際 head 與 original expected。
- 到達 stale 拒絕分支，尚未進 append。
- 原交易 cleanup／rollback rc，以及結束後交易和 statement 狀態。
- 是否 poison、是否仍可合法進行同實例唯讀核對。

不得依例外字串判定 stale，不得以 rollback rc 單獨判定 Δ0，不得另開 Tx 重建事件。

只需補這條正常 stale 負控所需的真實階段證據。**反對藉此一次實作 D/E/F 故障注入框架。**

### friend 範圍

優先沿用 C02 已授予 `V1ControlSupervisor` 的權限。

若既有 friend 僅位於 `ManagementPermit`，它不會自動取得 `Fresh`、`World` 或 `Db` 的私有權限。此時可在 Fresh 層限定主管的固定觀測接點，必要時採限定成員 friendship。

不批准新增通用 `Inspector`、`TestAccess`、任意 helper friend，或直接把主管變成 World/Db 全部內部能力的持有者。

---

## 四、固定 A–C 實驗矩陣

### 原條款究竟要求幾個根

原 A–F 明定「各自全新隔離根」，其中：

- A 明定兩個 `pending` 新根，另有預存在非 DB 路徑負控。
- B 明定正常 `pending` C→R，並有原鍵、異文、缺鍵及撤讀判別。
- C 明定一個 `pending` 與另一個 `idle` 新根。

原文沒有明定 B 每一個判別都必須有一個獨立根，但 C02 已限制只保留最近 original、拒絕後封寫，亦明確指出真缺鍵應使用新預登根。

因此，**不能將 A 根延用至 B，也不能把 B 的正常提交拿來充作 C 的合法先到案例。**

### 建議凍結的最小保守矩陣

以下採 **7 個真 DB 新根＋1 個非 DB placeholder 負控**。這是依現有接點提出的具體預登方案，並非原文已明定七根。

| 編號 | 全新隔離實例 | 固定程序 | 驗收 |
|---|---|---|---|
| A1 | pending α | 原工廠建根、移交、唯讀見證 | 1 root、manifest v1、history=0、原 handle 連續 |
| A2 | pending β | 同配置獨立建根，與 α 做真 foreign-pin 負控 | 1 root、同 logical root、異 pin、拒絕跨實例 |
| A3 | 非 DB placeholder | 固定 basename 已存在，經真正建例保留路徑拒絕 | 0 SQLite open、0 DB root |
| B1 | pending | acquire → 查 C → revoke → 查 R → 撤管理讀 → 再查 | 3 rows、兩次 Confirmed、撤讀後 Denied/Unknown 且無披露 |
| B2 | pending | 合法 acquire → 同鍵異文的固定合法格式嘗試 → 原鍵唯讀 | Conflict、維持原前綴、拒絕後封寫 |
| B3 | pending | 封存固定未出現原鍵，經合法受限途徑形成可詢問的未命中案例 | Unknown、原鍵缺失、無補做 |
| C1 | pending | 預封第二新鍵 expected=1 → 合法 acquire 到 id2 → 舊期望嘗試 | stale、該鍵 Δ0、總2 |
| C2 | idle | 預封待 C expected=1 → 合法 R 到 id2 → 待 C 嘗試 | stale、該鍵 Δ0、總2、sensor grant=false |

A1/A2 是一個需要兩個實例的身分對照問題。A3 是前置拒絕問題，不列入真 DB 根分母。

B1 的多個查詢是同一個正常生命週期內不同必要觀測點，不能當作多個獨立正常 C/R 根。

### B3 有一項必須先解決的設計缺口

**我反對直接用現行 C02 宣稱 B3 已可實作。**

現有條款只允許查最後一次合法嘗試的 original，沒有明確提供尚未 submit 的任意原鍵查詢。不能為測缺鍵而自行塞入 request bytes、偽造 pending token 或增加 `inquire(key)`。

可接受的候選方案，是在 B3 的新根固定一次格式合法、實際會因 stale expected 而於 append 前拒絕的 C 嘗試，讓 C02 真的封存該 original，再依法查無。

但必須先確認：

1. 原 C02 接受該 expected 的格式與封存時點。
2. 拒絕後保留合法管理 read，且未 poison。
3. 本案只計 B 的查無判別，不另計 C 的 stale 通過。
4. 精確參數與預期根前綴在 freeze 前書面預登。

若不能成立，B3 維持阻斷。不得故意觸發 D 類故障，也不得改成任意鍵 reader。

### B2 同樣需要預登精確異文

原文未提供具體的異文 request bytes。可考慮保持 admin、`acquire` 與 kind C，改為另一個原 codec 接受的固定值，經原同鍵拒絕路徑封存後查詢。

必須確認實際命中同鍵異文的原有路徑。若先被其他格式或權限條件拒絕，不能計入 Conflict。

C1 的第二新鍵名稱、C2 待 C 的完整規範參數也須事前固定。來源未載明的值，本裁決不代為宣稱已凍結。

---

## 五、oracle 與證據範圍

沿用原封存的五個 logical digest，不重新產生答案。

| 列 | 固定 digest |
|---|---|
| pending root | `12e0e507ecd150d473ff4c9a4d74f511e9e7ee03f240be54255ab42dca7da004` |
| pending acquire id2 | `27b5f5833c947db3936370b36586617de5d3e36882d05c722d0d93ab4d034f9c` |
| pending revoke id3 | `0cd95f646675fe8af1a2038b7029ba31a16d1454a762fc7bfb22712cd128d11e` |
| idle root | `a47198e72d9c08e4fa5573cd5b16842d91c6973fbe5a3797e4547fd2fefb1a2c` |
| idle revoke id2 | `7c7b6e775630c7c6bd9209deb7ff765189c025e720d3b82faa78d4ae39c6ba4d` |

每個成功觀測均要求完整規範前綴及原驗鏈通過，不能只比最後一個 digest。

### C 的 Δ0 必須同時滿足

1. 真正原交易鎖內的 stale 分支證據。
2. 未到達 append，原交易已安全結束。
3. 原活 pin、管理 read 和連線連續性仍可信。
4. 同一唯讀 snapshot 取得正確兩列前綴、head 及原鍵缺失。
5. 唯讀 transaction 正常完成。

缺任何一項，該案不得記為 Δ0 通過。

C02 對外仍可維持 `Unknown`。研究主管可以依上述額外證據記錄本次特定 stale 拒絕及 Δ0，兩者的證據範圍不同。

C2 僅證先到的 R 改變頭及感測 grant，舊 expected 被拒。不得宣稱已證明全部 action 撤權、管理讀撤權或真實等鎖競爭。

## 六、實際放行必須逐關停止

### Gate 0｜凍版、權源、環境

先核定完整候選 SHA、差異、固定矩陣、管理讀權、可信啟動方式、受控 parent 和資源。

DIR01 的空目錄證據不能代替全生命週期的環境保證。遇到無法排除的同 UID 非協作寫入、祖先替換、mount 或 namespace 改動，停止於 SQLite open 之前。

沿用原限制，每組單 CPU、編譯與執行合計 ≤90 秒、暫存及輸出合計 ≤8 MiB。正式執行前重新確認資源。

### Gate A｜先驗真連線、目錄與 close

A 必須真正取得：

- O_EXCL 預存在拒絕及 SQLite open 計數證據。
- 實際 readwrite、journal_mode=DELETE、synchronous=FULL。
- 原連線從建根、verify、Fresh 交付、觀測至 close 的連續性。
- 兩個真根及真 pin 的獨立性。
- 全生命週期目錄保管紀錄。
- 每個已開 handle 的 checked close 結果。

連線見證可使用內部生命週期計數與持有關係，不能外發 raw handle，亦不能用單純指標值相同排除位址重用。

| close 結果 | 裁決 |
|---|---|
| `OK` | 僅確認原 handle closed；其他條件另核 |
| `BUSY` | stillOpen，停止並保留 DIR |
| unexpected | Unknown，fail-stop 並保留 DIR |
| `NotAttempted` | 無 rc，不推定已關閉 |

禁止活庫 raw fileSHA、另開同 inode 的 fd/QFile、第二連線、舊 path reopen、清 hot journal 或重試同根。

**A 未完整通過，B、C 一律未跑。**

### Gate B｜正常提交及管理讀

A 通過後，另核 B 的固定負例與原鍵封存接點。

B1、B2、B3 各有自己的新根及退出證據。B1 必須先查 C 才能提交 R，R 後仍須在獨立管理讀權有效時查 R，最後才永久撤管理讀。

撤讀後的拒絕應有未進受保護 lookup 的證據。不能把一般 SQL 錯誤得到的 `Unknown` 當作撤權成功。

**任何 B 必要案例阻斷或失敗，C 不啟動。**

### Gate C｜真 stale 負控

須先通過原交易階段回條審查，再依序執行 C1、C2。

只有單主管排隊次序，沒有真 competing writer、忙鎖或另一 lock holder。原交易結束不明立即停止。

全程保留成功、拒絕、Unknown、未執行及各自分母。禁止失敗後自動換根重跑。

---

## 七、下一班可做與不可做

| 工作 | 方向裁決 |
|---|---|
| 建立單一真主管研究 TU，完成原 C02 前宣告 | 同意準備候選 |
| 串接 DIR01、C02、CLOSE01 真實程式路徑 | 同意準備候選 |
| 補固定同快照見證及真 foreign-pin 接點 | 同意最小差異 |
| 補原 Tx stale 階段及 checked cleanup 回條 | C 的必要前提 |
| 核對 B2/B3 真正可達性、凍結精確輸入 | 必須 |
| C++17 語法編譯真主管函式及既有相容 TU | 可另案安排 compile-only |
| 再建立大量純型別、假 permit 或合成 Inquiry 矩陣 | 反對 |
| 可由普通 CLI 直接 mint 的可執行主管 | 反對 |
| 未經新批准連結啟動、建庫、實跑 A–C | 禁止 |
| D/E/F、IPC、J、舊庫、資料、GPU | 禁止 |

語法編譯候選最多證明真主管函式能引用實際介面、私有存取正確、固定流程在型別上成立，以及既有 TU 的語法相容性。

未來實庫才可能證明實際 mode、原 handle 生命週期、真 pin、真讀快照、合法 C/R、stale 拒絕、交易回條及 checked close。即使 A–C 全部通過，也不推出故障恢復、敵對檔案系統安全、P1 全部權限或正式 runtime 准入。

## 八、給發起人的一次性授權請求草稿

> 請明示是否一次性批准 GENESIS 受信主管，僅依指定完整凍結 SHA〈待填〉及固定 A–C 預登矩陣〈待填〉，在主控另行核實的受控本機目錄內，建立全新空隔離人工 SQLite DB，執行預登的固定 C/R 管理操作及獨立管理唯讀核對。範圍限核定的新根與非 DB 路徑拒絕負控，逐關 A→B→C，前關未通過即停止，保留原件、完整回條、未知及未跑紀錄，不重送、不重開、不自動換根。禁止 D–F、IPC、J、舊庫、外部資料、GPU、第二 writer 及正式環境變更。此批准僅限該次指定研究，不授予一般 CLI 或未來版本權限，亦不替代主控獨立核對 freeze、環境信任及各關准入。

---

**最終方向：GO 準備最小真主管候選；NO-GO 實庫。**

優先解決 A 的真連線交付與退出證據、B3 的真缺鍵可達性，以及 C 的原交易階段證據。三者各自解決具體驗收缺口，無須再增加一層權威。

本輪維持正式 C/R、DB、IPC、J 執行數均為 **0**。未授權、未採納、未合併。