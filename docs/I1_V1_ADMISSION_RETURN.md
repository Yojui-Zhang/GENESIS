# P1 v1 實庫准入前審查（Dot 單一交回）

狀態：**預登／尚未放行**。本紀錄不授權開庫、J2 或採納；主控另裁。唯一研究支 `dot/i1-v1-admission-01`，起點 `cca0cac35eda3f10c5984968aa41ffc63becc58f`（`712e4584df990bafc8f4f7413909407c9efdf0c8` 為祖先），main 遠端 `adba7a65c1e11bdb2efff92a36fe2cf669776ac7`；獨立 worktree 起點無改動、同名本機／遠端一致，非主控工作樹。CPU11 一秒取樣約 98% idle（12 CPU），只在實驗編譯時單核。已讀 AGENTS、HANDOFF、PROJECT_PLAN、AL-1.4、I1_AUTHORITY、I1_ROW_PATH、SOURCES；不匯入 main-only test、不重跑 712e458 的 4 根 8 C/R 列／50 拒絕，未接真物理。R18、P0、J2、模型等原限制不變。

## 1 新建實例身分：預登與負例（只查源碼）

實際路徑（基準 `native/world/axial_contact.hpp:150–184`, `committed_projection.hpp:33–52`, `private_observation_broker.hpp:52–62`）：

```
World::create(path,cfg) -> cfg.check -> open(O_CREAT|O_EXCL|O_RDWR|O_NOFOLLOW,0600)
 -> close(fd) -> World(path,false,&cfg) -> Db(path,false) [sqlite3_open_v2 READWRITE]
 -> config+PRAGMA -> BEGIN IMMEDIATE -> manifest/表/觸發器/root append -> COMMIT
 -> w.verify -> w 析構／SQLite close -> 返回 void
 -> AxialSource(path) -> 另一 World(path,false) / 另一 Db 連線
 -> 讀 manifest/verify -> rootDigest；Broker probe 啟動後讀 head + fileSHA(path) 並記錄 READY
```

兩個別處合法新建、相同 cfg 的 v1 根在 V1Rows 的 hash 輸入一致，root digest 不包含實例識別（已有 I1_INSTANCE_SCOPE 證據）。時序負例 A：O_EXCL 保留空 inode α 後關 fd；可寫 parent 的第三方移走 α、置空 regular β；SQLite 按路徑開 β，manifest/root 均成功，建例者誤以為 α。保持 fd 只能保住 α 的生命，不把 SQLite path lookup 變成 α。負例 B：α 建根、verify、close 後，交付前換成同配置同根的獨立 β；舊 AxialSource/Broker 構造重新按路徑開啟，在初始化取新 root/head/fileSHA，內容一致亦可通過。即使事後 `fileSHA(path)` 相等，該讀用另一路徑解析，不能證明是否讀到原 handle。協作鎖只約束遵守者，O_NOFOLLOW 只保留第一次 open 的最後 component；祖先與 journal 也有名字。此兩個時序是靜態反例，不執行檔案或 SQLite 操作。

最小未啟用候選：不改原 Db、V1Rows、solver、manifest、request/row codec、既有 Tx/append；由同一 `World` 新建流程回傳 move-only `Fresh` 擁有者（獨占原 World、內含原 sqlite3*），`AxialSource` 接收並持有它，`Broker` 新構造接受一個 Fresh、path 見證只能作診斷，不能再用 path 重開世界。保留舊 path 建構式供歷史比較，**新實驗入口不得使用舊重開流程**。合法 fresh 僅由建根工廠生成，不能以舊 World/path/digest 包裝；移轉失敗後丟棄，重試另根而非原檔。可在可信監督端於工廠返回後、首次交付之前一次性 mint 既有 `request_scope::Instance`（快照外 pin），失去連線／程序重啟銷毀 pin，不以根摘要替代、不得從同名舊根恢復 pin。此候選只保留真連線，不實作 P1 pin/ACL/活授權，也不把 v1 ticket 的 rootDigest 偽稱 instance binding。

**必要前提**：主控在受信本機檔案系統的受信父目錄、不可由不受信者更名／置換任何祖先的環境下，新建私有唯一子目錄（0700；0700 不防同 UID/root），禁止其他同 UID 程序、探針或非協作程序寫入該目錄與 SQLite DB/journal/aux files，保證建立至 teardown 的路徑綁定與連線唯一性；新根只能可信控制端提供、絕不接外來 path 或 existing DB；先確認權限、所有權、非 symlink ancestors、檔案系統/locking 假設，不支援整庫還原、mount/namespace 改動。若不能成立，不得開庫，本候選不加自訂 VFS，也不以 fd/fstat 時點相等宣稱防競爭。實際 SQLite VFS 看到的 inode、競爭/替換、關閉/持續連線、清理、journal 與不可確知提交均未測。目錄遭破壞時封閉、保留原件與受信見證；不猜測、不沿路徑重開。

### 固定驗證與資源

只存未啟用 review patch（不套到正式源碼）及 compile-only C++ 型別測件，複製基準 header 到全新臨時目錄、套候選 diff、`g++ -std=c++17 -fPIC -Wall -Wextra -fsyntax-only` 編譯單 TU；不連結、不跑、不建/開任何 SQLite（含 :memory:）。編譯型別門：Fresh 非 default/copy，move 可用且不能由 path、World 指針建造；World 工廠返回 Fresh；AxialSource、Broker 可以接受 rvalue Fresh、不接受 lvalue Fresh；原 legacy ctor signature 不消失；候選 patch 只更改 ownership/建根工廠/監督入口，不改 txn/format/solver。此為編譯性與靜態契約，非實例相同性的實測。只讀官方技術說明若需核對；無外網資料或其他模型。每組單 CPU11、90 秒、臨時 8 MiB（先算輸入 bytes、command timeout、編譯結束 du；上限或不可確認即停止），工程修正最多三次只改 build 錯誤，保存失敗。若移轉須改舊格式/另建 writer、可從既存路徑造 Fresh、或不能保原 sqlite3* 生命周期，拒採候選。回退 `cca0cac`。不執行 P0、J1/J2、CLI、測試套件、讀取/新建資料庫，不向第二主機或 GPU 派工。

### 限定結果（priority 1）

未啟用差異／試件凍版 `b4e1e800721604966cab887798547321f6c3eb0e`：[patch](../research/i1_v1_admission/fresh_owner.patch) SHA-256 `1969c1c612760d0321cf9463a26ba88d9b205c77af211f8c09b392497f2d48be`；[compile-only TU](../research/i1_v1_admission/fresh_owner_compile.cpp) `14e763719a5125f7d36390f55ab5bc63b201254de8dbd5899c5f95b27b9dda51`。差異沒有啟用：正式 `native/world` 與基準逐字相同。`Fresh::take() &&` 僅可信內部持有人可取一次，moved-from 判空；Broker member 初始化先複製保留的 evidence path，再轉移 World ownership，無第二 `sqlite3_open_v2` 的程式路徑；**原持有同一 handle 的 runtime 可行性未驗**。public `take()` 並非權限隔離機制，不能交給探針，不從路徑證明現實身份。既有 legacy 構造式仍可開舊庫，只作歷史兼容；未來隔離試件須由受信入口完全排除此能力。工廠的 `open`/`close`/SQLite path-open 仍存在，唯一目錄信任假設不滿足則否決，亦未確認 SQLite 回傳的實際 open mode / journal mode。

實際命令（唯一一次，未連結，不執行編譯產物；僅複製源碼而非庫）：

```sh
# 從研究 worktree 執行
p=$PWD
dir=$(mktemp -d /tmp/genesis-v1-owner-XXXXXX)
git archive cca0cac native/world | tar -xf - -C "$dir"
cp research/i1_v1_admission/fresh_owner{.patch,_compile.cpp} "$dir/"
(cd "$dir"; git apply --check fresh_owner.patch; git apply fresh_owner.patch)
mkdir "$dir/tmp"; export TMPDIR="$dir/tmp"
(ulimit -f 8192; /usr/bin/time -f 'wall_s=%e peak_rss_KiB=%M exit=%x' \
 timeout 90 taskset -c 11 g++ -std=c++17 -fPIC -Wall -Wextra -fsyntax-only \
 -I"$dir/native/world" "$dir/fresh_owner_compile.cpp" $(pkg-config --cflags Qt5Core sqlite3)) >"$dir/log" 2>&1
```

[原始編譯收據](../research/i1_v1_admission/fresh_owner_compile.txt) SHA-256 `bb38a6e821c8623f012ed5658770259d2c574576727ef09244260709f346a907`，exit 0，全部 12 條 `static_assert` 通過（僅 1 TU，非執行校驗），1.62 s，245440 KiB peak RSS（RAM 不等於暫存），152343 bytes 總暫存目錄，0 次修正；Qt5 系統 header `QVariant::Private` deprecated-copy warning 原樣保存。0 個連結／執行、0 SQLite 開啟、0 新根、0 世界列、0 物理，兩個時序反例僅靜態分析，未驗異常目錄、S/I/O、busy、身份、權限、崩潰還原或快照一致性。**限定型別契約收件，禁止以編譯通過推實庫准入。**

官方 SQLite 來源：[How To Corrupt An SQLite Database File](https://www.sqlite.org/howtocorrupt.html)（已開檔移除／重名與共用 journal 的風險）；[Atomic Commit](https://sqlite.org/atomiccommit.html)（原子性依賴檔案、journal、鎖、檔案系統）；[open flags](https://sqlite.org/c3ref/open.html)（SQLite 的 EXCLUSIVE 不能當 POSIX O_EXCL，READWRITE 可能降為只讀）。須限定真實新根實驗才可檢查 `sqlite3_db_readonly`、`PRAGMA journal_mode` 回傳值和同一連線持續性，不以 exec 成功值作驗證。技術反審核對 move-only 封裝，只接受上述有限前提。

## 2 唯讀一致性（技術反審，靜態收件）

基準 `axial_contact.hpp:179,186–209,210–221`，`history.hpp:48–68`，`reconcile.hpp:8–36`，`request_scope.hpp:8–12,27–75` 及 `instance_scope.hpp:6–30`。`policy()` 的 manifest Query 於函式返回時 finalize，`verify()` 在呼叫 `verifiedRows(policy())` 前後未宣告 read transaction；後者按 meta count、legacy fence、ordered rows 三個 SELECT 取得證據。單 SELECT 可自洽，不能由多個 SELECT 推論同一快照（活 statement 的隱式交易也不可當 API 契約）。合法現在 v1 manifest 不會隨 C/R 變更，合法 append 被讀成較新完整頭未必是不一致，不能稱已在合法運作觀察到 bug；若另連線越權改 registry/fence、前讀舊 manifest、後讀不同版本的 rows，現在的「驗證」不構成同一組事實。真正 v1 `submit` 已在 `BEGIN IMMEDIATE` 後取得 policy、驗鏈、查鍵、頭與追加，**不可再包第二個 Tx**；歷史同鍵也走寫交易，不能借作對帳入口。

`Inquiry` 捕獲原 request bytes，不讓詢問者改鍵；但 Reader 是模板呼叫，文件要求共同 view，程式自己沒有保證。最小跨快照反例（目前僅規約／合成 reader，不是實庫已見）：A 時點有效 pin、原鍵相關權限為真，`permits` 後放開讀快照；合法撤權 R 或查詢許可失效；B 讀到原已執行收據且 lookup world/root/content 一致；`inspect` 可返回 `ReceiptOnly`，`check` 回 `Confirmed`，把前權限與後讀結果拼接。注意 v1 `State.grant` 是 A encoder sensor grant，R 不是通用收據 ACL，也不是全 action grant；C/R 的 admin 診斷權須另由受信監督上下文給定。舊 `Inquiry` request 是 J2 v2 prefix、帶 world/root/session/round/來源與 head 摘要/授權代次；v1 canonical principal/key/kind/expect/value 沒有這些欄位，**不可把 v1 receipt 改包成 v2、填空或當作有同根作用額度**。沒有實庫中的 P1 請求授權／額度來源，維持未知。此是不同於 14/14 人工 Inquiry 的真使用端約束，非重新驗舊判別矩陣。

最小待整合路徑（尚未實作／編譯）：在同一可信活 World/Db、單監督無重入、無活 statement/WRITE/poison 的邊界上，檢查無交易（autocommit flag 不是完整證據；舊 reopen ctor 仍有 manifest Query 活在作用域，不可巢 BEGIN；新入口避舊 reopen），`BEGIN DEFERRED` 後第一 SELECT 錨定同一 snapshot。在該讀交易內依序取得並核定同一 pin、實例及 trusted read scope，manifest → policy → legacy fence/history/完整 verifiedRows → 當前 head/授權／期限／額度（v1 只核 row cap、v1狀態；P1 v2 欄位未知）→ 從**原先封存的 canonical request**取原鍵、同文、與完整已驗鏈匹配的 receipt。依內部可信實例 pin 比對，不從 receipt、名稱、路徑復原 pin。所有 statement finalize 後以可判成功的 read finish/COMMIT 結束；發出結果需同一受信監督序列化權限與 publication，不在 SQL read/writer lock 裡執行 IPC、audit callback 或不受信外部程式。SQLite snapshot A 先於外部 R，交易只證 A 當時合法，不證結果發布時仍合法；若外部變動無法在監督端序列化，僅允內部 as-of 診斷或 `Unknown`，不向 peer 披露、不賦新權。SQLite 本身不能證現實身份、外部 permission 或當前能力。

| 唯讀輸入情形 | 允許診斷，不允許執行 |
|---|---|
| 原活 pin 在、受信查詢許可、同已驗快照原鍵／全 canonical bytes 與收據吻合 | Confirmed （v1 只證該已提交 C/R 列；不是新授權） |
| 同原鍵異文 | Conflict，不披露未授權 payload；不重送 |
| 異鍵既存 | 不可僅憑他鍵推斷本次已用；P1 OtherKey 需同根作用序號/額度已耗的已核證據，v1 無此 P1 欄位 |
| 查無／失去活實例 pin／reading/finish 錯／無法穩定快照 | Unknown；無原收據不等於可補做、非零行之保證 |
| 權限失效、錯 scope | Denied（必要時保守 Unknown），不 lookup 或外發 |

另有實際靜態完整性限制：`verifiedRows:197` 把 `q.number` 的 SQLite int64 直接轉 `int`，`history.hpp:65` 用 column_int64，非 INTEGER 也可被轉型。被污染的 id 4294967297 在本機典型 32-bit int 可縮成 1；parent REAL 1.5 可被轉為 1，比對 row digest 前已失去原 DB 值。這不是合法 writer 的可達 id（cap 256），也未建庫驗證，不擴污染矩陣。若未來聲稱異常庫可驗完整性，要在**原同一 SELECT/既有驗鏈**先核 raw 64-bit id/parent 及實際 storage type（`typeof(parent)='integer'`；id PK 保整型），界限 1..256、0..id−1 後才縮窄，不能另造 validator/writer 或回寫舊格式。缺此不得把損壞/外來非規範行當已驗合法，失去可信連續性仍封閉。

官方 [SQLite Transactions §2](https://www.sqlite.org/lang_transaction.html)、[Isolation](https://www.sqlite.org/isolation.html)（同一 read transaction 的持續視圖；同連線活 SELECT 中寫入的可見性不能推定），[get_autocommit](https://sqlite.org/c3ref/get_autocommit.html)、[txn_state](https://sqlite.org/c3ref/txn_state.html)（如採用須核既有 SQLite 版本／編譯相容，非本輪引入依賴），[column value conversion](https://sqlite.org/c3ref/column_blob.html)（轉換前核原 type）。來源只用於界定契約。獨立技術反方支持同一 read boundary，否決混用 v1/v2、跨 read/publication 撤權或僅依 autocommit。成本：唯讀原始碼與上述已公開文件，無執行/額外暫存實驗、0 DB 讀取、0 新根；正例與負例是規約推導、0 實庫案例。不改 `reconcile.hpp`/正式 runtime；缺實作與故障證據是准入阻斷，不是已修。回退同 `cca0cac`；priority1 patch可單獨審查但不解本項。

## 3 故障與退出（科學／技術反方，靜態收件）

`axial_contact.hpp:150–162,204–209`：Db::sql 只把 SQLITE_OK 轉例外、無原 rc；busy_timeout 1000 ms 回傳值也未檢；Tx 開 BEGIN IMMEDIATE、commit 成功後設 committed，解構直接 `sqlite3_exec("ROLLBACK")` 未檢查。鎖內從 `policy` 到 `verifiedRows`、同鍵、頭、`next`、append、commit 均為 SQL/內部數值與純列函式，無 Probe/Recorder/IPC；**保留唯一交易**。`private_observation_broker.hpp:67–109` 的提交例外 catch 位於 closed=true 的後段之前，依 inject 及 exception 字串分類，先做 log/witness；並不能由前段例外推明確回滾。歷史同鍵 L82 的 witness/log 也在封閉 try 外；成功返回 row 後才在 L83–107 對 head/log/capture 做 CommittedFailure 封閉。已提交但傳回 Row/Receipt 失敗甚至可能掉進第一 catch。`IntentWire::exchange:52–81` 先 sealed=true，D/ACK → audit/witness → Q/A → F/K → final witness/deadline → onProposal；不是 SQLite 交易，不可把 callback 用於 submit 或等待 IPC。500 ms 傳輸截止與 1000 ms busy timeout 不同；任何未來有權的提案必在獲寫鎖**之後**重核時限/權限/頭/額度，而非拿已完成 ACK 作授權。v1 中 J 只強制 tick0、舊 externalJ=0 等；不宣稱 R 撤除任意施力權。本班不做 J1/J2。

**獨立反審新增的決策阻斷：活 SQLite 連線不可用 raw file SHA 當見證。** Broker L14 的 `fileSHA` 使用 QFile open/read/close，基準 L57、L61、L69、L79/L82、L87 及後續 witness 都按路徑做活庫 CLI 外裸檔讀。SQLite 官方 [How To Corrupt §2.2 / POSIX advisory locks](https://www.sqlite.org/howtocorrupt.html) 明示 POSIX 進程持鎖路徑上，進程關閉同 inode 任何 fd 可釋放原鎖；即使裸讀不寫，仍可能破壞 SQLite 以同進程內鎖 bookkeeping 保護的交易。尤其 commit catch 在盲 rollback 後先讀 SHA，若交易仍活，可能不是只讀見證。此是源碼與 SQLite 契約推得的特定失敗邊，不是已實測庫損毀；舊 P0 順序成功不能覆蓋。故 priority1 compiled Fresh→Broker overload **不得作新實庫入口**：其 `boot()` 與 `witness()` 尚走裸讀。新 v1 無 J 隔離路徑只能沿 Fresh 原 World，由可信單監督直接呼叫既有唯一 submit 並以同連線已驗 logical row/prefix digest/原鍵作只讀見證；所有 SQLite 連線確認關閉且 journal/退出狀態已有證據後，才可獨立對封存檔做 byte SHA（不證原子提交或身份）。不刻意 rename/unlink 開著的 DB 作 adversarial 試驗，不讀 hot journal，不自行修復。任何當前需 raw SHA 才能判斷的路徑暫緩，不能以同一程序另 QFile/fd 避免。此缺口屬實際原生接點、不是 P0 重跑／同類矩陣。

以下所有 Δ 是**本次原鍵所致新列**，基線 n>0 含 root，競爭者合法列另計；「確認 0／1」均須保留可信原實例與正確快照、階段回條。不能把總行數硬固定為 n 表示無作用。已知回條與未知／拒／未測分開，沒有再送分支。

| 事件（基準程式點） | 證據與本次 Δ | 最小修正／退出與回退 |
|---|---|---|
| BEGIN 排隊後他者提交 C 或 R 換頭（L204–206） | 鎖後 stale expect 可拒新鍵，未到 append 的階段證明 Δ0，另合法提交可使總 n+1。R 為 sensor grant，P1 scope/時限需另驗 | 鎖後重驗原 scope/頭/額度／時間；不改 expect 或換鍵補送。回合先失效，對帳只讀；v1 不把 R 當全 action 撤權 |
| `BEGIN IMMEDIATE` BUSY/LOCKED | 僅相同活連線 entry 已知無交易、BEGIN 非 OK且未追加時，本次 Δ0；他者列數不保證。若原連線交易狀態不明、錯誤碼遺失，Unknown | 保留原 SQLite rc、階段＋entry autocommit/無 statement 證據，任何不明封閉。禁循環 BEGIN 重試；無跨連線寫入權。 |
| 追加前驗證／資源／舊鍵異文失敗（L204–206） | 若發生於確知尚未提交/append，本次 Δ0；既存歷史同鍵同文是本次 Δ0，非新作用 | 收據、scope、原鍵同文可唯讀確認；打開寫 Tx 的歷史 submit 不作 inquiry。任何 audit 錯仍封閉，不能改字串/新鍵。 |
| append SQL/step 失敗、追加後注入 L207 | 權威原交易未 COMMIT 或 rollback 對照後才知；checked rollback 結果、原同實例完整前綴及原鍵缺失時 Δ0；例外或裸 byte SHA 相同不足 | 明確 checked rollback，記原 rc 與 auto／active transaction 狀態；第一時間消耗／封提案，停止 raw witness；未能確認 Unknown。 |
| COMMIT_BUSY / 其他 COMMIT 錯（L161） | SQLITE_BUSY 可能交易仍活；錯誤有時自動 rollback；若 checked rollback 後可信同 snapshot 原鍵缺且 prefix 一致，可確定無本鍵。未知不是 Δ0，autocommit=true 不證是否曾成功 COMMIT | 不重試 COMMIT／submit；保留錯誤與最後交易階段，若未能安全結束連線則 poison/封閉；只有證明安全的唯讀入口才可對帳。 |
| rollback rc 非 OK / 回條遺失或被破壞 / 連線狀態不明（L162） | Unknown；甚至後來看同名根缺原鍵也不能推回原實例。保留可辨認的 n、n+1 候選，不能猜 | 不再透過此活連線走非安全讀寫，不進 submit、不 reset pin。封閉，保存原件，不動 hot journal、不另開舊庫。 |
| COMMIT SQLITE_OK，但 Row/Receipt 回覆遺失、`w.head`/audit/log/capture 失敗（L77–109） | 原 append/commit 階段確認且可信同實例已核原鍵與原文、prefix相關，Δ1、總至少 n+1。未保存成功階段則 Unknown 直到可信原鍵核對；無法確認不說回滾 | 先將活回合封閉／提案銷毀，再嘗試 audit；不能把 audit/派送成功當提交前提，不能補作用、不能用新鍵或舊鍵提交查收。 |
| IPC D/ACK、audit/witness、Q/A、F/K、截止或 handoff callback 故障（IntentWire 52–81） | 正常候選在世界交易外，未給唯一 submit 則 Δ0（只證傳輸情況）；回呼若非法有寫副作用便無此結論，按真結果 Unknown/Committed | 傳輸 sealed，錯誤銷毀整會話與一次性提案，回呼只移交資料不 commit；任何 retry、重建 wrapper、重複 D 都不得復活授權。 |

最小待整合故障接點：維持原 Tx/append、World::submit、純 V1Rows/codec/solver；把 raw rc、交易階段、checked rollback 結果及 autocommit 作執行控制證據，不把它們單獨當持久收據；若 rollback 無法確認或 active transaction 尚未結束，poison該 handle。由 trusted 控制端在所有失敗分支**先封閉/移交失效**再稽核，不借歷史 submit 當 inquiry。只在同一可信 snapshot 對原鍵核對；活庫 fileSHA 路徑退出。既有 Tx destructor 不提供 checked outcome、Broker 沒有完整 poison/封閉及新實例 pin；現在未能安全接入，不能聲稱已修。最小候選只在本班 priority1 patch；此項以實際阻斷與接點交付，未建立交易、未觸發 IPC、未生成失敗/實例/列，故所有表格 Δ 為條件預期而非測得計數，0 實庫／0故障案例。官方 [Transactions](https://sqlite.org/lang_transaction.html)（COMMIT BUSY仍可有活交易、部分錯誤會自動回滾）／[sqlite3_get_autocommit](https://sqlite.org/c3ref/get_autocommit.html)（連線交易旗標不是持久結果）。反審確認基準鎖內沒有 IPC，未來 integration 必須守此邊界。回退 `cca0cac`，保持已有 P0/舊 evidence 原件。

### priority 2/3 最小讀快照候選：事前固定（尚未執行）

依主控要求只補獨立可採納的 `World::verify()` 真接點；依賴既有 priority1 fresh ownership patch（凍版 b4e1e80），只作 research patch 另存，未啟用。新的 v1 試件入口若有機會只需 `Fresh::take()` 取得唯一 World，不進 Broker。最小變更在 axial_contact.hpp：

- 保留 `submit` 的 write Tx 和所有 SQL/列建構；`verify()` 進入時使用既有 Db 同一 handle，確認 `autocommit!=0` 且 `sqlite3_next_stmt()==nullptr`（保守無任何殘留 statement），不允許讀未提交自身列／嵌套 transaction；`BEGIN DEFERRED` → 既有 `verifiedRows(policy())` → 保證 statement 全 finalize → checked `COMMIT` 且回到 autocommit → 發出完整 rows。舊 reopen ctor 先結束讀 manifest 的 Query 作用域再 verify；legacy 接點仍不作准入入口。
- 任一 entry/BEGIN/查詢/finish 失敗不回 rows，保守標記 Db poisoned，使 `get` 拒絕任何後續原生讀寫；僅在確認該 read txn 已由本操作開始或 entry idle 後 BEGIN 失敗可能啟動交易時，使用既有 raw handle 做 no-throw cleanup、檢查 ROLLBACK rc/auto 狀態，保留 poison。entry 已有交易時不越權回滾他人交易，只拒讀與 poison，持有 Tx 自行解構。原 Tx 解構沿同一 checked no-throw cleanup，以免 poisoned 狀態下 get 拋例外；**不從這個 cleanup 推知持久提交結果**，沒有做 `submit` 的原 rc/stage 持久回條或完整 failure close，同一實例的唯讀對帳尚未實作。
- 不虛構 read scope、pin 或 query authority，不添 v2 API；本片回傳的 verified rows 只可在受信監督內部作 v1 as-of canonical key/matching 判別，禁止將 rows 外發 peer；尚未具體接入可信 pin、外部查詢權與發布的原子控制，不宣稱 Inquiry 永久權限或准入。因此優先權仍 HOLD。storage type/numeric 異常驗證、checked sqlite3_close、POSIX 活庫裸 hash 消除及真 busy/rollback 不在此片；只列必要門，不多造測試矩陣。
- 只編譯一個含真原 World 的 TU，不連結、不執行、不開庫。凍版後複製基準 source headers，先套 fresh_owner.patch、再套 read_view.patch，`g++ -std=c++17 -fPIC -Wall -Wextra -fsyntax-only`，CPU11、timeout 90s、tmp 8 MiB；預期型別證據 `verify()` return 原 std::vector<Row>、`submit` 原 Row、checked cleanup noexcept、Fresh factory interface 不變。靜態正路徑舊 `submit` 不呼 `verify`，負路徑 active autocommit=false／prepared stmt／BEGIN/SELECT/COMMIT 錯先拒／poison 且不回未提交 row，不聲稱有任何 runtime case。若需複製 verify/Tx/solver、額外 SQL writer、改格式、另造 scope 或包住 submit 鎖進 callback，即停止。最多三次只修編譯，保留 failure；0 實庫/IPC/J。回退 eec0b26。

### 讀快照／清理候選限定結果

凍版 `ca2bf4a2de85ffdacc0a16660b66cdc38b0570fc`；[read_view.patch](../research/i1_v1_admission/read_view.patch) SHA256 `9655c5555af1a0180af3f420378e4e86c63c90ef7c8b37aaa5ea6dc64db16490`，[compile-only](../research/i1_v1_admission/read_view_compile.cpp) `7256bbc0c83f5b0ae0974dd69e62f84b86420f596bf304ec156cb27c32f47468`。先複製 `cca0cac` 的 native/world 到 scratch、`git apply --check`/`git apply fresh_owner.patch`，再 check/apply 本片；按前述同命令編譯，改 TU 為 `read_view_compile.cpp`。本片只調整原 Db/Tx 與 `World::verify`，不是第二 writer。compile-only 的 8 條 static_assert（原 verify/submit/factory/cleanup 介面）全部通過；一 TU，exit0，1.61 s，245196 KiB peak RSS、159713 bytes tmp，0 個工程修正，Qt 系統 deprecated-copy 警告保留。[原收據](../research/i1_v1_admission/read_view_compile.txt) SHA256 `b90b5606d8144daf51c279f3f224c223eaca66248ca89238839151b1ff8c35b8`。0 連結、0 執行、0 SQLite 操作。

具體否決／正常邊（靜態非執行）：`Db::get` 在 poison 上先拒；entry 非 idle 不讀（不擅自 rollback 別人的活交易），正常 BEGIN DEFERRED 後同一原 handle 的 policy/verifiedRows，在 statement 全釋放後才 COMMIT/回 rows；read exception 一律 poison 並僅原 handle checked rollback cleanup，不再允該連線 query/write。`Tx` constructor BEGIN 錯顯式 cleanup（未構造完成不會調 destructor），當 write COMMIT 返 SQLITE_OK 先標記 committed，不會因後來交易狀態/回覆/稽核 throw 而走錯回滾宣稱。write BEGIN/COMMIT 錯先 poison、析構以 noexcept raw cleanup 看到 rollback rc 及 autocommit/stmt 狀態；rc 本身未持久記錄給上層、仍無可信原鍵對帳或實際已執行/回滾分類，不能用目前 Tx bool/poison 當作已提交與否。既有 World::submit/append/solver/codec/row byte 全未改動。舊 `Db` 的 sqlite3_close deleter 丟回傳值（[SQLite close](https://sqlite.org/c3ref/close.html) 未 finalize statement/backup/BLOB 時可能 SQLITE_BUSY）；World 析構本身不證全連線關閉，候選不新增 fileSHA，將來若結案取 byte SHA 必先 checked close 及無存活連線＋journal 狀態明確，否則保存原件不讀。實庫未驗全部 read cut、busy/commit/rollback、環境文件、權限、原鍵與提交持久性，更未驗 J。

**只收條件式編譯候選。** 本 patch 沒有具體讀權/實例 pin 的真 caller，因此不實作 `Inquiry` 的假 reader 或新增權限層；v1 預先封存原鍵的判別由受信原 live instance / 同一 verified logical view 所支持，但 release／ACL／故障回條仍須實際窄入口。完整 gate 尚未成立，HOLD 不變。若外來污染有 storage type 問題，SQLite BLOB affinity 未必拒 TEXT，Query::blob 自動轉型可能掩蓋原 storage class，等 bytes 不保證 UNIQUE 的 TEXT/BLOB 語意相同；未測異常 schema/原始列型別，禁止把污染當合法讀證據。可在同 SELECT 先核 manifest/request_id/request/state/event/digest BLOB、id/parent INTEGER、範圍與已驗 canonical key 唯一性後互拒，不另建 schema 或矩陣。回退 eec0b26，或僅採第一片 ownership，不啟用 Broker 新入口。

## 4 合併裁決與未執行的 v1 隔離新根計畫

**裁決：暫緩 / HOLD，不能依本輪候選直接開庫。** 已能用同一既有 World/Db 路徑回傳原所有權與設計一個同 snapshot read verify（兩片編譯性已驗，不用第二 writer、不改 v1 row/codec/solver）；但根目錄與 file identity 信任、活實例 pin 的唯一 mint 與可信 scope、讀取結果的發布邊和原鍵對帳、write 階段 rc/checked 回條與失敗後安全關閉未被合成一條可信真使用路徑。新增實際 blocker 是舊 Broker raw fileSHA 開／讀／關活 DB 的鎖風險，不能把 ownership patch 的 `Broker(Fresh&&)` 當可啟用驗證入口。第二片只保證候選語法與靜態 fail-closed；poison 或失去可信實例後不能為對帳復活。任何需複製權威、寫新 schema、開有存量舊 path 或以 raw hash 自證身份的方案均否決。兩位獨立 reviewer 覆核以上正負邊；未取得實人、真庫、可信 ACL 或學習證據。

**主控可逐片審查的最小差異**：`fresh_owner.patch` 的 `World::createFresh` / `Fresh::take` 保原物件（不採 Broker overload 實庫入口）；`read_view.patch` 的原 World read verify / connection poison、原 Tx 最小 cleanup guard。兩片仍未啟用，無正式檔案差異。若另行准許研究實庫，先有一個本機可信小型 **C/R-only** supervisor 試件入口，只接受剛新建的 Fresh 並持有同一 World/Db，全期不建立 Probe/Broker/IntentWire、不走舊 path constructor/CLI、不接受外部 path 或內容。不做 J、J2、第二碰撞、舊庫或 v2 writer。須先實現一次性 trusted pin（既有 `Instance::fresh` 可候選，僅可信主管 mint，不在重開或重試 mint，兩根 pin 相異才繼續）；同 pin 綁定真原鍵、原 request canonical bytes、權限與單讀 view；row extent/type 核查若作異常資料完整性主張須滿足第2項。原 Tx/submit 唯一追加，前後階段可內部記錄而不把未提交 row 發出。write error 封回合並保存原 rc、階段、可核對回條、rollback/auto 狀態；無安全回條時保 UNKNOWN，不能以清除 poison 或重開新 writer補做。**待主控審查完此窄入口、具體預登、停止條件及另行授權後才可能執行。**

### 將來試驗位置及程序（以下全部未執行）

僅 es912 單 CPU（先再查占用）、每組總編譯＋執行 ≤90 s、暫存/輸出總 ≤8 MiB，沿用 256 row cap（本表 ≤3），不跨主機/GPU、不得調舊 solver/codec。擬由主控授權後在受信本機家目錄下選擇既有確定受控的 parent（例 `/home/es912/genesis-v1-admission-runs`，**目前未建立／未核資格**），每組 `mkdtemp` 產生全新隨機 0700 子目錄、固定單一 basename `world.sqlite`；先核所有者、無 untrusted ancestor rename/symlink／同 UID 非協作員／foreign mount，記 directory dev/inode、保留 fd 只作佐證，不假裝證 SQLite 連線；path/aux 檔全期不可替換。任何 preflight 不能證 此信任前提，停止而非換舊路徑。不得特意 unlink 已開 DB；可另在新子目錄放未開的無害非 DB placeholder 作 O_EXCL 拒絕，禁止打開任何已存在專案 SQLite。之後唯一建根入口證實 readwrite 與 synchronous=FULL、journal_mode=DELETE實際回傳、connection 生命期、同一原 `sqlite3*` ownership、無第二 writer，不使用活庫 raw fd；關閉時須 checked close（現 Db 未保證）或不做任何 byte hash，保留 journal/原件。每組一項固定問題，不能在同失敗根重送、修改鍵、重設 parent 或自簽授權。

**精確 oracle（不用本次輸出作答案）**：沿 `cca0cac:tests/i1_row_path.cpp` 由先前封存 P0 receipt 固定的真 C/R 規範與摘要。不讀其資料庫或重跑 P0。兩相同 cfg 只重現 logical content，不視作同一實體。

| 設定／列 | 事前固定 logical digest |
|---|---|
| `Config{"pending",1,1,100}` root id=1,parent=0,state tick0 grant true | `12e0e507ecd150d473ff4c9a4d74f511e9e7ee03f240be54255ab42dca7da004` |
| `Request{admin,"acquire",'C',1,3}` id2,parent1, tick3 grant true | `27b5f5833c947db3936370b36586617de5d3e36882d05c722d0d93ab4d034f9c` |
| `Request{admin,"revoke",'R',2,0}` id3,parent2, tick3 grant false | `0cd95f646675fe8af1a2038b7029ba31a16d1454a762fc7bfb22712cd128d11e` |
| `Config{"idle",1,1,100}` root id1 | `a47198e72d9c08e4fa5573cd5b16842d91c6973fbe5a3797e4547fd2fefb1a2c` |
| `Request{admin,"revoke",'R',1,0}` id2,parent1,tick0 grant false | `7c7b6e775630c7c6bd9209deb7ff765189c025e720d3b82faa78d4ae39c6ba4d` |

以上只凍精確參數與先前 ledger hash；全部 C/R 所以外部 impulse/work、動能與耗散均 0，無碰撞或真感知 learning。v1 root schema 保留 legacy history=0/trigger fence。每組核整條規範 request/row state/event/digest、id/parent/key 與唯一作用與控制列數，而非 SQLite 物理 bytes 相等。reader 是可信監督的內部同一 view，查無仍 UNKNOWN，不能以 `submit` 查歷史，observer 不接完整 rows。需記建例 pin、同實例切點、權限失效、各階段 rc 與前綴（不漏異常；若無可信證據行數 unknown），不洩漏 actor 私史。

| 固定待測組（各自全新隔離根；尚未運行） | 事前期望、反例及否決 |
|---|---|
| A 身分及新根路徑 | `pending` 各新根 1 root、history=0、manifest v1、PIN A/B 不同而 logical root digest 同。拒異 pin 及預先存在非 DB 路徑（0 SQLite open）。必須由同一連線交接，不能用另一 handle 重開或僅以 SHA/文件名通過。未知 path custody 即放棄。 |
| B 正常 C/R 與唯讀原鍵 | `pending` root→acquire→revoke，3 rows 順序及以上 digest。原 scope+原封 canonical bytes 唯讀確認 C/R 對應行、不追加，同鍵異文 Conflict、查無 Unknown、撤掉 query scope 後 Denied/Unknown不披露。後 admin 查詢是否允許須依本次獨立 query permission，不把 sensor R 推廣全域 admin 權。0 補做、0 J、0 其他 writer。 |
| C stale / 撤權負控 | 在新 `pending` root 固定第二新鍵與 expected=1，主管合法 acquire 先到 id2；舊 expected=1 拒、本案 Δ0、總2；新 `idle` root 先合法 R 到 id2，原待 C舊 expected=1 拒、Δ0總2。用原兩尾 digest；C/R 撤權和 action scope 分開。此僅 queued stale、非真等待競爭，勿寫成真 locked wait。 |
| D 追加前、追加後可確認失敗（兩根） | `pending` 固定 acquire。最小受控 pre-DML 故障及原 L207 append後 inject 分開；只有可信階段與 checked rollback/原 pin 同 read snapshot 核根 digest、原鍵缺且完整前綴時，總1本案Δ0。若控制端刻意拿走 outcome／原 pin，即使另有內部診斷也必對 caller Unknown、不重送。當前寫回條尚缺，未補足則不允此組。 |
| E COMMIT 書入後回條或 audit 失敗（兩根） | `pending` acquire 已附加並 COMMIT_OK，再在受信 supervisor 原 submit返回與輸出回條之間丟失回覆，或 audit 故障；本案 Δ1、總2，封閉後受信同 pin 的只讀原鍵和完整行/digest 匹配才確認，無重送或 capture。未保存確定 commit 證據或核對權時 Unknown，不能反推 rollback。 |
| F 真忙鎖／換頭／未知 rollback（**額外須具體核准**） | 要驗真 BEGIN_BUSY，需受控新根的另一無 DML 測試鎖持有者（非第二 writer）；要驗 COMMIT_BUSY，需受信 read transaction 持有 shared lock，確認只保留唯一 writer；未有此核准/隔離證據則記未測。成功/失敗與總 rows 跟原鍵分開，BEGIN非OK未追加為本案Δ0；COMMIT_BUSY/rollback失敗仍 Unknown 直到 checked rollback + 同 pin prefix 原鍵缺。不得用故障 flag 冒稱真 SQLite locking，亦不用真外部寫者造 concurrent head change。單一監督排隊 stale 不能替代真正等鎖後競爭；本輪不放行。 |

**停止／回退**：任一不具可信目錄／實例／checked transaction、讀權未定、非法提交／原資料被開、未授權 disclosure、cursor/receipt mismatch、異常 raw storage/type 未確定、SQLite mode 或 byte/file custody 不明、資源/鎖超限、意圖回合被重建，立即停止，保存結果（含 UNKNOWN、未跑、拒及完整分母），不重試原回合、不清 hot journal 或回寫舊檔、不自動換根重跑。若允許新根 fail 後保留隔離產物，仍不從舊根還原或重開 writer；分支回退以 `cca0cac`、第一片之前 `ee028bc`、第二片之前 `eec0b26` 的提交選擇，不需改 main。三次工程修正上限與本班止線不變。

**已驗總分母／成本**：2 組單核純語法編譯 2/2，12+8=20 條 type assertion（不是獨立根/學習樣本）；原 Qt 警告兩次保留。實際 compiler wall 3.23 s，峰值 RSS max245440 KiB，tmp 每組152343/159713 B、兩目錄合計312056 B，兩組0修正。兩個身份時序、同快照跨讀、raw hash/故障等是約束與靜態反例，不充作實測分母；0 DB open/create/select、0真根、0列、0 IPC、0施力、0 true fault/lock、0訓練。上表 A–F 全部未執行，沒有通過真實戶的案例或持久性證明。權威/格式/source 檔及 AL/MAB、HOLD 不動，只在研究支提交。主控下一步需明示是否接受兩片限定變更及補齊真正窄入口後的另案准入，非本次已同意開庫。

## 5 獨立續研後收束：活回合 wrapper 重建不等於一次性生命週期

反方從 `cca0cac/native/world/intent_wire.hpp:8–11,46–55,61–64,76–81` 與 `private_observation_broker.hpp:26–40,66,122–149` 找到新的靜態決策缺口，非本班 v1 無 IPC 試驗重複驗證。`IntentWire` 已禁 copy，但 `sealed` 與 `lastDispatch` 屬**該 wrapper**，`IntentWire(Probe&)` 公開。用同一仍活 Probe P，新建 wire W1 並送完一輪 D(tick11→12) 後 lastDispatch=12（同 wire 較舊 acquired 不會通過）；或 W1 在傳輸/稽核失敗 sealed=true。只要 P 仍活，受信 caller 卻能構造 W2(P)，本地條件重置 lastDispatch=-1、sealed=false，前 D 在其 acquired>lastDispatch 與時間檢查可重新符合，繞過 **wrapper 本地**的一次性拒絕。原 `Probe::deliver(frame)` 也能直接送 D。原回合通訊測件只有限同 wrapper 重報/負控，未證全活會話不可能造第二 wrapper 或走 legacy path；真正子程序會不會接受第二 D／副作用是否成立、是否能重送有效 ACK/K，均未知，不能稱已驗 replay/攻擊。傳輸 return 或 onProposal 的 round bytes 可複製，不是作用能力或真觀測依據。

最小真接入前提：同受信 supervisor／Probe 活世代只能擁有唯一 wire，私有構造/限定擁有者（或一次性 lease 同 Probe session 內永久登記），不將借用 Probe 可供任意 caller 重建 wire；禁止同新 profile 再呼 legacy poll/requestIntent/Probe::deliver。當整輪傳輸完成、audit 與合法來源 witness 都確認且時計仍有效，由真 supervisor 內部 move-only 單次提案綁原實例 pin/來源/head/角色/權限/本次回合，回呼只移交，不在回呼或鎖內 IPC 提交；進既有唯一 write Tx 前先取走提案（任何結果不可歸還），獲鎖後再次重驗；明確放棄或故障先銷毀**整個活會話**與未用提案、不得重新 wrapper 或 D，世界既有已提交事實保持，成功新提案也不表示直接可作用。多輪 transport 本身可支援不同來源，但不由 wrapper 計數擴一個 P1 作用額度；缺真正可用 scope/統一權威接點則停止。此不需通用 router、第二 writer 或持久側錄活授權；本班無真正新 caller、無權開真 v1/P1，故結案 **條件式 NO-GO**，不開任何 actor/IPC、不重跑 D/Q/F/K 既有 3/60 輪矩陣、不新增第三片。靜態路徑正/負推導各一類，0 動態事例、0 額外編譯或 tmp、未驗截止/回合會話/撤權／真正作用；回退 `0f0e0f2`。要求主控於後續合法新 profile 接入時先鎖一次性會話權利及銷毀點，並另設同 wrapper 與跨 wrapper/legacy path 的正負對照，不在本班放行。

## 交回索引

基準 `cca0cac`、預登 `ee028bc`；priority1 freeze `b4e1e80`／收據 `09ba7a3`；priority2 `98672db`；priority3 `eec0b26`；read view 預登 `486f7ac`、freeze `ca2bf4a`／收據 `d0f6513`；合併裁決 `0f0e0f2`；本節為最終收束。交付唯一紀錄及兩組未啟用 patch/compile-only/log，不修改正式文件（除指定新回條）、正式 source 或 main。暫緩；沒有合法實庫/真 supervisor caller 可進下一真研究，停止本班，不新增同類合成矩陣。下一次須主控閱讀本回條並獨立裁定 patch 採用範圍、trusted root、窄 C/R 入口與 fault outcome 及另行放行，而非 Dot 自行 re-run。
