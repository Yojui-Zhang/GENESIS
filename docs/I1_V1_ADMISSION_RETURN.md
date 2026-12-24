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

## 2–4 待獨立反審及合併判斷

尚未完成；任何預登與編譯通過均非實庫准入。
