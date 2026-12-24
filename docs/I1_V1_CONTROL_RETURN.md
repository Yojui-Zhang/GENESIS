# Dot 02 · P1 v1 單一受信管理範圍（隔離候選）

**預登；未放行實庫。** 起始 `62703fd3f4dd679235fe82b12f7825c59e2ac6c8`，指定 `dot/i1-v1-control-02`，remote main `eeea2c0a1103755e7bb2732b8b5300d64aaec6ee`。`56c3b91898b2c0397cc16a8de9886369d7366088` 為祖先，起始 native/tests 與之相同，同名遠端／本機一致，獨立 worktree clean。只改本隔離支指定 `native/world/axial_contact.hpp`、`tests/i1_v1_owner_compile.cpp` 及本紀錄；`857cfda`、main、AL/MAB、治理、模型保留。已讀 AGENTS、HANDOFF、PROJECT_PLAN、AL-1.4、I1_AUTHORITY、I1_V1_OWNER、上一班回條。CPU11 1秒採樣約99% idle；單 CPU 90 秒、每組 tmp 8 MiB，最多三輪只修工程錯誤。禁 SQLite（含 memory）、IPC、writer/actor執行、P0/J1/J2、資料與權重、GPU或第二主機。舊 A–F 全未執行。

## C02-01 預登：唯一 C/R 受信管理接點、原鍵讀取與否決（非正式 I1 C/R 里程碑）

決策：是否可將上一班 Fresh/讀快照候選收斂為只受限 C 時間推進、R 感測權撤銷的管理入口，而不複製唯一 World::submit 路徑、放寬門檻、設第二 writer 或虛構授權。若可，只給主控審查；若仍缺可信主管/目錄/pin/故障回條，A–C 亦不能申請實庫。舊 A–F 與 14/14 Inquiry、P0、同構合成矩陣均不重跑。

- 管理授權的真發行者欠缺，故本候選 `ManagementPermit` 為不透明 move-only 型別，private ctor 僅約束未實作的受信 `V1ControlSupervisor`（沒有 public mint，不給 actor／普通呼叫者）。直接 `createFresh` 無 permit／錯已核 path/manifest／已消耗 permit ⇒ **在 open 前即拒**；同 token 不能復用，legacy `World::create` 保留其原歷史用途但新試件禁用。Future 僅真主管在另行 owner 放行、受信新根/目錄校驗、真管理 ACL 證據建立後發 permit；綁固定絕對乾淨 path 與 exact cfg，獨立管理 query 許可由主管受信授予、不是外部 bool/peer 或 sensor grant。此是可信 C++ 程序的型別限制，不是抵抗任意同 UID/C++ 惡意程式。缺真正主管／真授權即 fail closed。新根工廠仍 O_EXCL→SQLite path open（前後非 inode attestation）；必須受信完整生命期目錄，不支援同 UID 惡意替換、祖先/mount 或整庫還原，無法證即停止；無活庫 raw fileSHA。
- `Fresh` 私有原 World/Db，唯一擁有者可移轉、不可 copy，moved-from 無權。真新根 create 後，僅一次內部隨機 nonce 綁含 world/root bytes 的活實例 pin（同名/摘要不能還原 pin；無跨重開權）；查現在 verified root、綁定與 C/R-only 已驗前綴、原 handle owner；pin/目錄/主管連續性失去，封閉寫與查詢，無 restore/reopen 路徑。`advance(key,expected,tick)` 與 `revokeSensor(key,expected)` 固定 admin、kind C/R、R value0，不收 arbitrary Request/J/inject/handle/path/World、無轉接 Broker。private shared submitImpl 沿原 BEGIN IMMEDIATE→policy/verifiedRows→歷史鍵→stale/cap→next→append→commit；唯一新模式在原鎖內驗 owner+pin+原規範 bytes、限制 C/R 歷史、拒任何已存鍵（即使同文），舊 submit 仍歷史兼容。不能用外層 verify→submit、回傳 id/parent 或已存同鍵當成新追加。一次操作先封寫／保存本次原 canonical bytes，正常回傳後才可接受**另一新鍵／新請求**；拒絕、不明、異常皆不可重送/補做，即使未 poison；受信主管可永久封閉。正常 `Committed` 只證 native submit 返回已完成的原 commit，另時點 read confirmation 分開；任何例外／COMMIT結果不明、未保存回應，caller `Unknown`，不可憑字串、cleanup rc、autocommit 或原鍵缺推未提交。
- 管理 query 與 sensor grant 完全分離：不透明 permit 獨立管理讀 scope，可永久撤管理讀權、無公開授權復活；R 只改 sensor grant。只供同活 owner 的 `inquireOriginal()`，不接受外部 key/raw/token，不轉交 full rows 或路徑。保存最後一次原合法嘗試 canonical request，成功或 UNKNOWN後僅可在可信單序列主管（無 concurrent caller、外部撤權和 publication 由其序列化）內部明示 read scope，同一 World verify `BEGIN DEFERRED` 內核 pin+管理scope+原字節+manifest/chain，完整 statements finalize、read COMMIT後內部比對同快照中的原鍵canonical bytes與該列 digest。相符 Confirmed（已有該原規範列，不證本次重送新增）、異文 Conflict、無鍵/不明/poison Unknown，拒絕/未知不披露 row。不能用 submit對帳，無 read-after-poison 恢復，不能僅靠 root摘要、名稱、供caller填 pin 或 bool做對帳。若真 ACL/續存權限/活根不明則封閉，非新 P1 v2 權限。
- 原同 SELECT 在轉換前核 `typeof(manifest)=blob`（唯一 id1）、`typeof(id,parent)=integer`、`typeof(request_id,request,state,event,digest)=blob`、legacy history/fence；raw int64 檢 1..256、0..id−1 後才 narrow，同一 view canonical key 明確唯一、重用原 V1Rows::replay。SQLite TEXT 與 BLOB 可能等 bytes 不等storage class、id 4294967297/parent1.5 可轉、異鍵同文不自動修；不另 schema/codec/solver/列公式或 Db writer。Scope 與歷史 C/R pattern 在已驗 rows 上確認。

最小可否證正／負編譯：固定 `tests/i1_v1_owner_compile.cpp` 的 C/R bounded signatures、原鍵 inquiry、撤管理讀與封閉；permit/Fresh/Tx 不可 copy 或由 path/raw/World/任意 bool 自行 mint、有效 Fresh 不可對外 .submit/.get/.take/.path/.observe/.audit/.verify/任意 key inquire/向 Broker/AxialSource/World 轉型；不能外部構造任意 J/inject 參數途徑。保持原 legacy CLI + supervisor 同一 C++17 `-fsyntax-only` 三 TU，無 main 執行/無連結，既有 V1Rows/transition/schema/append/commit 同一原件，原 submit 唯一操作流程只加 private 模式與新profile的原鍵拒絕。源碼差異核對，任一型別/唯一權威/權限邊不符拒。若原署名或編譯錯，只修工程錯不改預登門檻，保留所有日誌/退出。回退 `62703fd`。無真庫、I/O、ACL/實例置換/錯誤、碰撞、鎖／材質／學習測試。

### 首輪凍碼、編譯結果與真反例（未採用）

凍碼 `606d6fd321f894e5987212fa1fcebd2a1c356e9d`，axial_contact.hpp SHA-256 `66730e2ad04518f32a828e978917195c96399fa1be46b07e0cfa0e75a19e7222`，compile TU `02fad35d6ef9fcdd53c13c0f382635c86ff00ff08f0201ba2033202b721087d8`。原 owner、CLI、supervisor 三 TU 同一命令 -fsyntax-only exit0，29條 type assertions，4.97 s，peak RSS 253952 KiB，tmp 4135 bytes，log SHA-256 `7d1a26adb973c4db037b92cc0230ee7fc0316dbd54fc25e7d375e290f3245632`，原單行收據 `wall_s=4.97 peak_rss_KiB=253952 exit=0\n`（尾部換行），0 trace/error/warning，沒有產物連結或執行。**編譯性通過、不採初版**：獨立反方指出真安全邊。管理 write 鎖內 `policy` / `verifiedRows` 或 `owner->checkWrite`（含 pin/foreign J）曾拒時，原 Tx 清理若成功可不 poison，`Fresh::command` 捕獲之後仍保留 queryAllowed、pin。若不可信路徑/外來 writer/資料被改回原摘要，再查 original 可能重新得到 Confirmed；不是一次可信既有 append 錯，而是**已觀察完整性/實例連續性失效**，不能恢復信任。靜態反例，未開庫或仿造損壞資料；信任私域原則不允許該外部變動，但發現失效仍須封閉，不能事後回置自證。

### 修正一（先預登，僅靜態／語法）

同一原 Tx 在既有 `policy/verifiedRows/owner->checkWrite` 範圍失敗（任何例外無法核可信 integrity）只對管理 owner 模式永久 `db.poison()` 再 throw；保留原 cleanup，未加入第二 Tx/validator、舊合法序列不變。stale／已存鍵拒／append 或 write 結果不明另行保留既有處理，若原 handle 未 poison 且已有可信 scope，方可只讀對本原鍵；不偷用該事實稱已 rollback。明確 `CommittedNewRow`（native 成功回傳，不證外部收到）與 `ConfirmedOriginalRecord`（原鍵同文歷史列存在，**不證本次新列 Δ1**）。Frame/外部 reply loss 即使本地 writeReady=true，仍需要真正受信 supervisor 封閉本會話，現無此來源，D/E未具申請條件。先前 C02-01 根 mode 回讀在新根 COMMIT 後；管理模式同原建例流程以 actual readwrite、PRAGMA DELETE/FULL 核對移至建 schema/root Tx 前（舊 legacy 不變），管理 `createOwned` 的 verify 同時要求**恰一 root**，缺任一 fail closed，保留可能已 reserve 的隔離檔、不清除、不重試、不重開。有 nonce/身分 mint/後續驗證錯亦封閉，不把 path或相同摘要當有效根。這只修具體反方安全缺口，不改 codec、schema、solver、行公式或另跑舊矩陣。不實作真 permission supervisor 或檔案目錄證明。原 Request::from L60 已強制 `r.bytes()==b`，replay非root再查原 raw key，root exact "root"，故 legacy key 字符尾換行並非 raw canonical bytes 不同的豁免；不改合法舊 key 或 trim，不重驗既有矩陣。A 兩 pin/根的真獨立查核、管理 scope/發布、B最後一筆原鍵（C須先query再R；歷史衝突後封寫，缺鍵對照不能再買新鍵）、C排隊stale與D/E/F真故障均未具實際執行前提。

重驗僅原3 TU同一命令/29條（含命名若需要小型額外靜態 trait，不加運行矩陣）、單CPU11/90s/8MiB。任何編譯/安全語義不符保留負結果及停止；本輪第1修正，回退 `606d6fd` 或起始 `62703fd`，仍未執行 SQLite、IPC、作用、舊P0。

### 修正後實際候選及編譯回條

修正凍碼 `2e2e70e7427a0fbd07d5ec4c7e959d2bf70d5fd6`，axial_contact.hpp SHA-256 `d753528a52c5be3e10aa9ce6d3af3339d0dade3b32e82b8a26da02e30d0f6d1b`、`tests/i1_v1_owner_compile.cpp` 原同 SHA `02fad35d6ef9fcdd53c13c0f382635c86ff00ff08f0201ba2033202b721087d8`。唯一第二輪三 TU exit0，29條 static_assert（未執行任何 main），5.21s／peak RSS 254928 KiB／tmp 4135 bytes；log SHA-256 `be3d9ce48f3679d67b6fb30fddf7a9b72782e3d4a017140088241707132bd0ad`，原單行 `wall_s=5.21 peak_rss_KiB=254928 exit=0\n`。兩輪完整收據如上（因只有單行，原文同置唯一回條，不產生額外報表），0 warning/error，第一次是語法 pass 但靜態反例否決，第二次是1項工程修正組。每組暫存4,135B，未超90s/8MiB，總 compiler wall 10.18s、peak max254928KiB；兩輪29項同型別對照（58次 assertion，不是58獨立案例），3 TU ×2，0 連結、0 runtime、0 卡/真DB/SQLite open或query、0 IPC/P0/J/GPU。重現只允執行以下**編譯**，禁止連結或啟動：

```bash
# 在指定研究 branch 的隔離 checkout，未初始化 DB
export TMPDIR=$(mktemp -d /tmp/genesis-v1-control-compile-XXXXXX)
(ulimit -f 8192; /usr/bin/time -f 'wall_s=%e peak_rss_KiB=%M exit=%x' \\
 timeout 90 taskset -c 11 g++ -std=c++17 -fPIC -Wall -Wextra -Wno-deprecated-copy \\
 -fsyntax-only -Inative/world $(pkg-config --cflags Qt5Core sqlite3) \\
 tests/i1_v1_owner_compile.cpp native/world/axial_contact_cli.cpp tests/private_observation_supervisor.cpp) >"$TMPDIR/log" 2>&1
rc=$?; cat "$TMPDIR/log"; du -sb "$TMPDIR"; sha256sum "$TMPDIR/log"; exit $rc
```

**程式核對（靜態、非真庫結果）**：[axial_contact.hpp](../native/world/axial_contact.hpp) `ManagementPermit` 私有造、move消耗、path+manifest 綁定、`createFresh` 缺permit在任何 open 前拒，true authorized supervisor 並未實作；舊 `create` 只共用私有 createOwned，保留 legacy API、禁止新 profile 調用。新管理實際 readwrite／DELETE/FULL checks 在原 World root Tx 之前（statement先 finalize），新建同一 connection，verify要求恰一root才mint；nonce/模式/驗證失敗保留隔離原件、不補做，非原檔案 identity 證明。管理 read grant 不借 sensor `State.grant`，receipt中的新自有命令回條非歷史查詢 permission。Fresh 只有 C/R/原鍵詢問/撤管理讀/封閉，原 World/Db/permit scope/pin/完整rows均私有。每次新 C/R 先 consume 再進原唯一 `BEGIN IMMEDIATE`，同鎖內核 manifest/raw列/chain/scope/pin/C/R-only 前綴，已存鍵拒絕不走 legacy return，舊 submit仍可 idempotent；驗鏈、可信實例或scope不明永久poison，再乾淨cleanup也不能查對，原stale/duplicate/append錯不以字串判分類。原 Transition、Event、V1Rows、Schema、Append、Tx/Db 本身不改；唯一 submit flow僅加owner模式與 read gate。raw SQLite storage type 和64-bit界先核、canonical key unique、原 `Request::from`/replay/manifest+digest檢查，不改格式；有更嚴格讀校驗但**舊實庫相容未驗**，不能因CLI語法通過冒稱已讀舊archive。

`inquireOriginal()` 對最後一次封存合法 original bytes 只讀；獨立管理query scope關閉時不查、R後是否可讀全看管理 scope；可信單主管序列化必要且尚無真外部權利，無 publication/ACL實測。原持有者+pin+完整鏈在同 read Tx 核對，再只比同一已驗 snapshot中的原key與原文，`ConfirmedOriginalRecord`僅表示原規範列存在（可能是歷史同文、不是該次新追加/Δ1），`Conflict`/`Denied`/`Unknown`都不提供其他row內容。查無不能宣告未提交。`CommittedNewRow`只限正常內部函式回來，若主管未收到，不允記成已成功或已失敗、更不允直接新鍵接續；真正 supervisor 必須對未確認交付封閉，現未實作；對外失敗回條、rollback持久證據及 checked close依舊欠缺。poison從未復活，且新實例不支援舊根重開；無liveDB fileSHA。raw identity篡改/實例連續性中斷等是真靜態反例，**未觀察實庫損毀**。

### A–F 申請資格裁決（本班六項全部未執行）

按上一班 `857cfda` 的固定計畫 A–F：沿用已封存 `pending` C/R 3行、`idle` R 2行之 logical digests，不取任何舊SQLite。主控可審查本最小 diff；**A–C 全部仍不具實際申請資格**，因真可信主管／permit 發行不存在，不是本班允許實庫；不可由此補簽。分項如下。

| 組 | 已具靜態條件 | 欠缺／裁決 |
|---|---|---|
| A 新根、相同內容不同實體 | Opaque permit與 path+cfg 拒錯、同一 ownership沒第二open、管理模式前檢且只1root、內部隨機pin。compile-only 不能構造假permit、不能向legacy Broker/World轉接 | 無可信新目錄/ACL/owner同一實例/兩個真pin鑑別證據；尚無主管mint及安全的真 A/B證據出口；實際 `sqlite3*`-inode連續性/ownership未驗，close未檢；HOLD。 |
| B 合法 C→R、原鍵詢問 | 窄簽名C/R、read選擇與R相互獨立，同一verified snapshot、精確bytes/歷史同鍵拒write、新命令回條與舊原鍵讀命名區別 | 無具真主管/查詢scope/輸出序列化；只存最近original，必在R前查C；歷史衝突嘗試會封寫，後續不能換鍵補做，不能同根把所有負例列當獨立試次（真缺鍵應用新預登根，不重做舊B分母）。0 真列、0 acl；HOLD。 |
| C stale／撤感測權 | 原鎖後檢 head、既有 C/R → read；stale拒時本次呼叫只說 Unknown（無原回條），不依錯字串推Δ0。若原連線安全、scope可信再核原鍵與完整前綴，只證當時記錄 | 真 stage/rollback證明及原鍵缺之同view／固定前綴未驗；排隊stale不能當真wait、R只sensor，不是通用管理權撤除；未建根與可信權限，HOLD。 |
| D 追加前／後 fail | 原Tx、不明例外封寫，明確 integrity/owner seal；無 raw fileSHA 或 retry path | 沒有原rc/stage持久回條（rollbackNoThrow rc OK 不證已rollback/零列）、監督端故障注入未接；不做/需真正故障回條另審。 |
| E COMMIT後回覆／稽核遺失 | `CommittedNewRow`只內部commit return；`ConfirmedOriginalRecord`只原鍵已存在，Unknown不可補做 | 真外部回覆不明時需 supervisor 先封整個write會話，現在尚未接；即使 locally正常 return，不能據此斷主管收到了。缺同實例的合法只讀故障回條/checked close；另審、不做。 |
| F 真忙鎖、競爭、rollback 不明 | 保留原 BEGIN IMMEDIATE、lock後 scope/頭、無 IPC/重跑 | 真測試鎖 holder/實際等待、COMMIT_BUSY 或 rollback 各路證據需在全新可信根另行准入；禁止注入假旗冒稱持久性/互斥。未執行、HOLD。 |

**合併裁決：條件式編譯候選收件；C02-01 HOLD 實庫准入和 J2。** 一組工程修正後兩反方靜態評估，保留第一輪語法pass／安全否決與修正，不重跑 P0、Inquiry或真庫。下一真正接點必須是獨立主控分派的、已驗可信目錄與 ACL/permit 的窄主管、同原先連線持有的真pin及原根證據、checked transaction/故障回條/close。沒有真正 supervisor 即沒有合法新 Fresh 构造，故不得開庫。此候選不可合併 main；回退 `62703fd`（起點）或 `606d6fd` 僅追溯首輪失效，均不採作實庫。依本班 HANDOFF 可另從本支已推節點開獨立 session ownership 研究支，無通訊執行，不混入管理入口或真正 C/R。

## S01 獨立 session ownership 接點（不合併本管理支）

決策：上一班確立同 Probe 可用公開 `IntentWire(Probe&)` 重新建立 wrapper（`sealed/lastDispatch` 重置），或走公開 legacy `Probe::deliver/intent`。此班因**真接入前有明確不同的型別可達性缺口**，依HANDOFF另以公開管理節點 `10679c5e875a5da3058a5ee72618898de177b1ab` 開 `dot/i1-v1-control-02-session-01`；獨立實作者負責唯一寫入，管理支只索引，不合併其歷史/檔案、不接 C/R/World/作用。預登 `674e47fe2a9dc5f6ec4e5ec5b6025f62bbc8a3ab`、凍碼 `22b2613a318e6fbd9a90f57fb625463c2dd48748`、已推核收件 `9ffe76b725f94b941696835ccdc40264b23956de`。[獨立回條與重現](https://github.com/Yojui-Zhang/GENESIS/blob/9ffe76b725f94b941696835ccdc40264b23956de/research/i1_v1_control_session/README.md)；僅research檔，不改既有 transport。原有同 Probe 第二 wrapper 的型別正控「未呼叫函式實體」仍可同時造兩個 IntentWire，亦能呼 legacy D/I；不能從型別正控推對端已接受 replay。

候選 `OwnedIntentSession final` 私有直接 Probe peer + IntentWire wire（只在同一 peer 初建一次、逆序銷毀），不接既存 Probe/IntentWire、不公開兩者或 raw/send/receive/deliver/intent/reset/rebuild，不 copy/move/assign/subclass；只允新 holder 窄 `exchange/pid/close`，std::ref 轉發 noncopyable functor 到原同步 guard（非真 capability）。[候選檔](https://github.com/Yojui-Zhang/GENESIS/blob/9ffe76b725f94b941696835ccdc40264b23956de/research/i1_v1_control_session/owned_intent_session.hpp) SHA256 `3fffcfe2f4794cec09b3324b2af99ca55876112b615ecb8afda1cf7b190564b2`；[語法試件](https://github.com/Yojui-Zhang/GENESIS/blob/9ffe76b725f94b941696835ccdc40264b23956de/research/i1_v1_control_session/session_compile.cpp) `f13aec26356277f15504526e2dbb468006628ace7b759a7d4b3e3480fd25b57a`。一 TU、兩個未呼叫正控函式body（legacy同peer兩wire、候選非copy callbacks）及17條 static_assert保候選型別表面；exit0，CPU6／1.75s／254632 KiB peak RSS／scratch4141B／0 修正，無連結／執行／開SQLite／IPC。原[收據](https://github.com/Yojui-Zhang/GENESIS/blob/9ffe76b725f94b941696835ccdc40264b23956de/research/i1_v1_control_session/receipt/run.txt) SHA256 `21965e01cb0ff13684f326d57cf4eb0eb7ac35c0f3e9cac4a78cb0fbd85fb9d2`，compiler.txt 空SHA `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`，time.txt `a2d5d8a5da850760fc845a3dab60d0158998e9919de4d8b22766c00cc0e98f87`。兩位獨立唯讀反審限定接收。0真process/ACK/K/replay/作用或學習樣本。

**邊界／裁決**：新受信 holder 的普通公開入口不能對同一私有Probe重建wire或回legacy；legacy裸Probe/Wire仍有原缺口、同sid新process不能冒同活實例、PID不是權能。失敗已進入的 exchange 靠原wire seal拒再用，close終止；直接成員不在callback中reset，避免當外層stack活時重入失敗造成 premature destruction。**被callback捕捉的同owner重入拒絕不額外封外層已進合法round**；真正 supervisor 日後須確保封閉/放棄/析構整holder與待提案，失敗後peer可能仍活到析構；未測 kill/wait或對端實際停止，不能聲稱已自動銷毀、實際防重播或阻止callback對其他物件副作用。嚴格單受信caller、無惡意同進程程式，不是沙盒。保持S01 conditional static interface accept，實際IPC／活授權整合仍HOLD，非P1准入。回退子支丟棄或 `10679c5`，不更改C02-01。此班無真主管/合法實庫/有決策價值的新題，收束，不造重複type矩陣、故障模擬庫或工具。

## 本班合併交回

管理端 10679c5，session獨立 9ffe76b。兩位反方末審同意各自有限收件。三組 compiler-only（管理2、session1）共11.93s，peak compiler RSS max254928KiB，每組tmp4135/4135/4141B；2次管理3TU+1次session1TU，29+29+17條型別assert與2從未叫函式正控，不當獨立科學分母。一次管理修正，原初版的靜態失效封閉反例保留。所有A–F、真新根、IPC、J、訓練皆0且HOLD；正式I1/First Mind未過、不聲稱First Genesis。只有主控可審查是否採用這兩個獨立研究成果與下一真受信入口。禁止本班自行合併、開庫或延展舊範疇。
