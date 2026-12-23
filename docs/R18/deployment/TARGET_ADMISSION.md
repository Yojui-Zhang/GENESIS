# R18-D｜目標部署的靜態入場草案

**裁決狀態：在任何 A/C 預約前拒絕。** 這是可供獨立覆核的部署規格，不是可執行的入口。現有證據不足以證明完整目標執行映像、512 MiB 全樹記帳、8 MiB 所有新寫入或 30 秒內回收且收據可取。沒有修改或執行[無條件封閉的舊 guard](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/guard.py#L1-L5)，沒有傳送 27 個缺件、跑 F03、載入器、數值讀尺或任一幾何臂。原[兩站差集](https://github.com/Yojui-Zhang/GENESIS/blob/8ecd358072fc9b24debb40570c4d7d832a2fd50a/docs/R18/deployment/SOURCE_DIFF.md)與[5% 科學判準、硬限及耗額規則](https://github.com/Yojui-Zhang/GENESIS/blob/0687522cb70a802c4f657c017603d1ef0ba00a14/docs/R18/DIAGNOSTIC_ENTRY.md#L19-L29)不變。

**本輪新交付。** [來源 Python 逐檔上界](SOURCE_PY38_ENVELOPE.tsv)固定 byte 長、SHA、套件與角色；[候選配置與比較值](TARGET_ADMISSION.candidate.json)區分來源、目標及未證項；[部署證據的欄位規格](TARGET_ADMISSION.schema.json)列出必須逐份反駁／驗證的 14 項。這三者均是資料。就算未來某份交件符合格式，也只可能進入獨立審查，不能啟動。

## 1　把幾何量尺與有權的見證者分開

| 舊封版責任 | 新候選放在哪裡 | 不可省略或偷換的證據 |
|---|---|---|
| [時鐘、身分、掛載、v1/v2](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/guard.py#L36-L139)原由 worker 讀 proc/sys、用 ctypes 計時與裝 filter | 由**已受界定**的外部見證者查指定 invocation 的 PID 身分、命名空間、掛載／FD、UID／caps／seccomp、全部 cgroup 階層與限定 CPU。工作側不給 host proc/sys、管理 socket 或任意裝置。 | 見證者不等於「不用計算」。其進程、暫存、IPC、kernel/page-cache 和最終回條都須納入。F02 的兩 FIFO、64 KiB scratch、等待後才降 memsw 屬舊正控，不是正式批次的限制。 |
| [管理器及載入器核對](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/guard.py#L218-L261) | 245 管理器的身分、build、屬性語義和唯一 unit 由有權者獨立證；只有該角色可查預先核定的本機 IPC。原兩支 ELF 的解析仍須在與 worker **相同的不可變 root／loader 查找規則**下核出，不能用宿主結果代替。 | 舊版沒有的 RuntimeRandomizedExtraUSec 不能當 0，也不接受只看 systemctl 長度。同 UID 或同路徑不是 invocation；需 pidfd／啟動刻度、cgroup 與不可變檔案身分。任何正式 loader 證明要在本案已准的時間和資源內，而非現在試跑。 |
| [原件校身分、量尺、A/C 作業順序](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/case.py#L58-L132)、[純數讀尺](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/measure.py#L58-L90) | 隔離內只留已核科學程式與固定 I/O。純量尺不 fork、不啟管理器；將需要外部動作的 `run_case` 順序轉成外部受限調度與固定結果協議，由新、獨立覆核的 dispatcher 實現；**此版沒有該可執行檔**。 | 先在正式時鐘內校 43 個原角色／43 條路徑、核 B/C 身分（B 不進抽面／讀尺）、驗 A/C 原靜態條件；A/C 封存細面正控和區間必須先落帳。不得只存 hash 或移除原本的失敗路徑。 |
| [預約、exec／完成與留存](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/guard.py#L140-L216) | 每次由受界定的 dispatcher 啟動固定 inspect/check 或純量尺之一，不能同時工作或逃到外部 CPU；配置必須容納 1 個監督者和最多 1 個序列子程序，不能把 F02 單程序 TasksMax=1 的結果照抄。 | A 先預約再核 exec、完成、輸出、暫存、強制四預覽、閉合／方向、每臂原 max_tests／靜態 PASS／零未驗、正 span 與舍入區間，再進 C；不重試。若在不可重發預約後失敗，照實耗額並標 exec 或完成 UNKNOWN。不能由 PID 或 exit=0 假定成功。 |

維持 24³ 粗原場、17 位原細面正控、保序面與 signed volume，下界／上界及 Euler 0 等規則不改。最終只對比同層 C/A 閉區間：全內（含邊界）、全在一側外、其餘 UNKNOWN。A/C 的兩層分母分別取同層 A；不能從兩個截點推第一次跨線或修復，也不將 B= C 的原始 bytes 算成新樣本。

## 2　「Python 閉包」分三種，不冒稱已實際載入

1. **來源已封的比較範圍。** 以系統兩個 dpkg 清單 `libpython3.8-minimal:amd64`、`libpython3.8-stdlib:amd64` 為界，版本均 3.8.10-0ubuntu1~20.04.18。只讀套件明列、指定標準庫根內、root 所有且 group/other 不可寫的 regular `.py`；不列其他帳戶、site-packages 或 venv，不讀 pyc。500 檔共 **9,753,221 B**，其 TSV 指紋 `e859cf89ce73d09b966316ac3ac19f7fdbae96d5e0f7e9257eca93d2e19b1965`。另有兩個套件列出的 symlink（sitecustomize、sysconfigdata 別名），未跟隨／納入；絕不為此開放 customization。套件列 44 個 lib-dynload 名稱，不是全部都允許。
2. **來源的語法比較集。** 由候選檔所列的 17 個啟動／科學根出發，靜態解析 `import`、`from`、套件父與存在的子模組，包含條件和未呼叫函式；251 檔、6,406,418 B。其餘 249 檔、3,346,803 B 只列最外層比較範圍。語法圖仍出現 86 個無同名套件常規 .py 的頂層名稱，包含 builtins、原生擴充、非 Linux 分支或非必要選項；不能將「沒有 .py」一律判成有或缺。動態選 codec、freeze importlib、C 擴充和 dlopen 不在這張圖。TSV 是精確內容清單，不是 import trace，也不證 251 為最小集。
3. **正式需要的是目標自己的封存**，不是照搬上述 500 個檔。按 `role, logical name, path under root, resolved regular object, package/version, length, SHA, mode, immutable origin` 逐項列目標的解譯器、PT_INTERP、固定模組根、frozen/builtin/extension 身分與 ABI、啟動 codecs、實際允許的純標準庫、擴充及每一層具名／條件 ELF。不同目標版是新管理候選，不是原 R12 重新編譯。未出現在白名單的 file fallback、動態 import 或 dlopen **拒絕**；沒有可證的目標閉包就不能入場。刊出的來源指紋只是對照。

**啟動與條件細節：** 新設計須在 Python 第一行執行前由外部封不可變 root 與整份解析器。固定 x86-64 little-endian、`-I -B -S`、locale／UTF-8 模式、cwd、允許的完整環境與有序搜尋路徑；確保 stock interpreter 與明載入的原生工具、擴充使用其已證 loader、RPATH/RUNPATH、soname alias、ELF ABI/version、cache 與無 preload 的規則。UTF-8／必要的 JSON UTF-16/32 情形須按已封資料明示；不得默默靠使用者編碼設定。Python 3.8 的 `-B` 不阻止讀已有 pyc：在 immutable root 內排除所有未封 pyc、zip、.pth、site/usercustomize、任意 pyvenv.cfg 或不受控路徑；若選擇保留已編譯碼，連其魔數、內容及同源性也須另核。不使用整個 stock venv 或 host 標準庫目錄的無條件 bind。新包由外部核查批准後，受限 launcher 才能引用明名的科學檔。

純工作側直接使用的角色包括 `sys, os, pathlib, hashlib, json, struct, zlib, fractions, re`。必須核清 decimal／_decimal、實際 JSON 加速、_hashlib／固定 SHA-256 提供者、_struct、zlib 與啟動 encoding 的實際實作／條件 fallback；Linux 下哪些是編入 interpreter 內，應由已封目標 binary/ABI 證明。固定 helper 只接受已核資料，不接受任意模組名／可執行輸入。若外層採 Python，另封其 `ctypes/_ctypes`、`resource`、`signal`、`subprocess`／posix 能力、librt／libseccomp 等明列動態載入、manager CLI／API 與依賴；不能因此將這些權能放進量尺 worker。候選 JSON 列本地 9 個相關 ELF 指紋和靜態直接相依作比對，沒有執行其中任一候選程式。

### 目標實核：哪些相同，哪些仍是候選

I 在目標只讀已命名的兩個 Python 套件（版本 3.8.10-0ubuntu1~20.04.6）。N 在來源另按同一規則重算：只計既定標準庫根；同根 `_sysconfigdata` 別名在兩站各列一個**邏輯名稱**，對外的 `sitecustomize.py` 不跟隨。以相對路徑／位元組／檔案 SHA 依位元順序排序後核整份清單，完整雜湊與範圍見[候選資料](TARGET_ADMISSION.candidate.json)。

| 同格式靜態索引 | 來源 | 目標 | 結論 |
|---|---:|---:|---|
| 套件明列的純 Python 邏輯名 | 501／9,779,055 B | 501／9,762,067 B | 兩份清單 SHA 不同；來源的 500 個 regular 檔 TSV 不計別名，不是這裡的分母 |
| encodings 子集 | 123／1,428,307 B | 123／1,428,307 B | 完整索引 SHA 同為 `10f74710809e068a005074d2257bf69b76610330650773241a0442366b099667`；未證哪些在執行時載入 |
| 套件完整 lib-dynload 名稱（非白名單） | 44／2,748,656 B | 44／2,748,592 B | 整份清單 SHA 不同。目標的五個具名擴充另逐檔封指紋，不把 44 個全部放入 worker |

目標以靜態 PT_INTERP＋傳遞 DT_NEEDED 取得：Python 基本組 9 檔／9,567,512 B；候選科學 Python 加 _json／_decimal／_hashlib 為 14／13,049,896 B；候選見證 Python 加五個擴充及 rt／seccomp 為 19／13,422,792 B；systemctl 12／6,093,944 B；磁碟上的 systemd 36／18,338,904 B。**去重聯集 48 檔／25,864,024 B，不能相加。** 函式庫 cache 只作定點提示，不作即時解析證明。_json 無 DT_NEEDED，_decimal、_hashlib、_ctypes 分別另依 libmpdec、libcrypto、libffi；符號表中的 PyInit 名稱不是 import trace。245.4-4ubuntu3.20 是目標管理器回報版本；磁碟 systemd 及共享庫指紋已記，普通權限未能從 `/proc/1/exe` 核對正在執行者，**不能**冒稱 PID 1 已綁至該磁碟檔。這些靜態範圍比上輪更明確，仍未使外部資源證明成立。

**I 的目標反證（定點、未執行）。** 內核 5.15.0-67 的 config 指紋為 `236d1bf241129bc341a3a935d9bc6560aa680182a87b9bff298281eaf0e592af`，MEMCG、MEMCG_KMEM、MEMCG_SWAP 均啟用。所查 v1 root 與 system.slice 皆 `use_hierarchy=1`，但 RAM、memsw、kmem limit 都是近乎無限的 `9223372036854771712`；kmem 的 current 與 peak 非零，move_charge=0。system.slice 的 Delegate=no，管理器回報 Memory／Swap／TasksMax 為 infinity。擬定專案父群在所查 memory、CPU、pids 定點與該具名 unit 未見，不是全機搜尋。可記帳功能存在不代表已為這個 job 設限；kmem 非零也不證特定作業的全部 kernel 增量已歸屬。**不得去改這兩層共用祖先。**

## 3　新入場順序、預算與最快的拒絕點

| 邊界 | 必須交出的先驗證據 | 何時否決 |
|---|---|---|
| **t₀ 以前：本輪 v1 候選** | 只容通用、非本案特定的有權部署基礎：未處理本件的唯讀映像、專案專用空父群、有效階層與可驗配額、可信單調時鐘及獨立留存通道。管理帳另記建置、傳輸（若另裁）、空間與權限。所有屬於本件的預約、讀工件、warming、檢查、臨時 unit／leaf 建立都算在正式 t₀ 後。 | 若本輪 v1 首先就沒有**從起點有效的專用父界**（原 AS 或其他等價路徑另須從首動起有各自完整證據，見下），或不存在有界時限／交接的證據，僅靠舊 manifest 即可拒絕；不以搬資料、F03 或試跑求證。 |
| **記憶體與 CPU：本輪 v1 候選** | 此方案的父群須在首個本案程序前同時硬限 memory 和 memsw，v1 use_hierarchy=1，驗祖先／成員／所有並行活動；每階段單核固定、每 worker 一執行緒、無平行子作業。以 `M_parent_cap + E_outside <= 536,870,912 B` 表示：父群（含 RAM+swap）和真正未納入父群的共享頁／cache、kernel、manager/observer 等可歸屬外溢上界相加不能超過總額；須避免雙算，也不能假設 E=0。 | 先設滿 512 MiB 父群再讓外部 observer 無界，或等到 GO 前才降 memsw，均失敗。記錄峰值、host swap 是否開啟、單個 AS 限制都不是正證。若給父群預留較小數額，外溢的有限額仍要證；不要求停全機 swap。 |
| **寫入** | 同時約束單 work tmpfs、暫存、輸出、強制預覽、日誌、資料／inode metadata、manager/IPC 寫入、回條輪換及獨立交接。必須給 `W_native+W_temp+W_admin+W_metadata+W_receipt <= 8,388,608 B` 的可執行上界。已刪／覆寫也列帳；若保留舊 24 KiB×64 次回條，資料寫入本身即 1,572,864 B，不能因只有兩個槽而只算 48 KiB。 | tmpfs 的峰值容量不能單獨限制反覆寫、外層 journal 或 metadata。外證若隨輸出無界成長，就不啟動。永久原件 staging 若將來另批，不能轉移正式開始後的費用。 |
| **截止、回收與收據** | t₀ 是**首次本案動作之前**；包含正式驗輸入、讀庫／量尺、兩臂、失敗動作、收據、交接與完整釋放的同一單調硬期限。必須有 `T_work+T_abort_reap+T_receipt_transfer <=30s` 的可驗上界與預留；關閉 writer 後核無成員、退出碼、cgroup/私有掛載狀態、收據可取（而不是已請求停止）。 | 一般 I/O 可能不可中斷，SIGKILL 已送不代表已回收。未證等待、儲存或管理器延遲上限時，不能靠 RuntimeMax、timeout、快速舊正控或事後時間戳承諾 30 秒。 |
| **狀態與成本** | 分開 job 預約／A、C 不可重發預約／可證 exec／完成／驗證／收據可取；任何缺證保留具體最早階段、已用額與 UNKNOWN。完整用途在同一受界定批次，原 43 角色不因 37 SHA 去重而免驗。 | 尚無有效 provider 就不預約兩臂；不能透過換名稱、換主機、把檢查先假裝是「免費行政」或其他列重跑。 |

### 兩條可否決的記憶體方案，不是新增硬門檻

512 MiB 是**本作業整樹及其引起的實際緩衝與外溢**；與作業無關的全站常駐背景不列，作業引起而記在別處的增量不可假裝是背景。

- **原有 AS 替代路。** [原規約](https://github.com/Yojui-Zhang/GENESIS/blob/0687522cb70a802c4f657c017603d1ef0ba00a14/docs/R18/DIAGNOSTIC_ENTRY.md#L24-L26)允許已硬限監督者 AS ≤64 MiB、同時至多一個無法再派生的非特權子程序 AS ≤384 MiB；其餘最多 64 MiB 要完整覆蓋作業造成而尚未列入的檔案／未映射 cache、tmpfs、kernel、provider 與收據等增量。已計入 resident/mapped 的共享頁不可當作新的額外消耗再加；反之，僅有 AS 或 RSS 數字不能證實完整涵蓋。若監督者自身 hard AS 已是 64 MiB，不能假設子程序可自行提高到 384 MiB：可信建置方須事先證明序列子程序上限和權限。
- **v1 父群的具體候選。** 讓 broker、witness、worker 自 t₀ 同屬預設 memory 與 memsw 均不超過 **384 MiB** 的專用階層；外部已知檔案頁最多 **64 MiB**；其他尚未計入的 job 增量最多 **64 MiB**，總和仍是 512 MiB。43 個具名角色若每個不同來源 inode 個別按 4 KiB 取整是 **23,326,720 B**，第二格最多剩 **43,782,144 B** 給目標 root／runtime／其他合法讀集。這個數只算已列資料，不能把全部檔案必定在父群內或所有未映射頁必定在父群外當成事實。第三格須給 kernel、未入帳共享／管理增量及留存有依據的數值；缺一即拒絕。Q 的頁表例在「3 個 mm、每個 384 MiB、q≤128 等附加假設」下是 11,833,344 B；未核實 mm、稀疏配置 q、體系結構及其餘 kernel 項時，不能拿這個例子證明 64 MiB 足夠。這兩條都不排除有完整證明的其他等價方案。

**寫入配置候選（非已證配額）。** 3 MiB 原生輸出與暫存＋1.5 MiB 原有回條累計（64×24 KiB）＋0.5 MiB 外部留存＋3 MiB 配置、metadata、管理／日誌等＝8 MiB。每格都要有實際可施行的整批累計或足夠保守的有限上界；不能把可反覆覆寫的 3 MiB tmpfs 視為總寫入 3 MiB。原生預覽、失敗路徑、控制 IPC、短命檔、收據對外移交不得跨格漏帳。

**時限的故障模型。** 原規約不是要求對停電或無關的全站災難承諾普適 WCET。部署方須事前說清正常受控平台的 CPU 排程、核心／管理器干擾、I/O 與服務回收的範圍；同一單調 watchdog 在本案首個動作前生效，設提前停止與回收／交接預留。不超過 30 秒（≤30 秒）、收到完整獨立回條及回收證明才可對本次個案接納；實際超時、不完整或未知均記失敗與已用額，不因外部故障再試。不能將事後觀察的秒數或多次 PASS 當作事前機制；已知在故障模型內可能有任意久的不可中斷 I/O 且無替代可取回證明，則該部署不能放行。

**本輪獨立反駁。** Gemini AGY（Google OAuth、Neon Low、plan／strict／sandbox、新空目錄、停超額點數、無 API key）僅看公開抽象契約。一次提交 SUCCESS；CLI 回條 16.662515829 秒、完整外層 19.0919 秒，均非單純推理耗時。其意見是「有限輸入＋有限 tmpfs＋watchdog」不自動證明整樹回收與可取收據，還要界定 CPU／核心／manager 干擾及回收服務。Q 補充：超限觀測可駁回，上百次順利退出也不證時間上界。採納為明確故障模型與證據義務，並非新試驗或科學結論。

**目前最省成本的反例與停止。** 現存 F02 的等待階段證據本身即能駁斥「從首個指令就有合計限額」。上輪不同內容的 target systemctl 駁斥「等長即同版」。即使準備好全部 Python 名稱，舊工作側讀 proc/sys 的需要和 F02 實際 000 遮蔽也不能同時直接滿足。這三個靜態事實足以拒絕目前組合，不需要新增作業、移件或觸碰共享系統。更新 source/target 逐檔閉包、提出能處理這些反例的外部提供者及可驗上界之前，A/C 仍為 0/2；本文不製造新程序、服務或科學結果。

## 第 0 列唯一交接：先證一個沒有工作程序的專用父群

**下一步只判定「245 能否在不碰共享主機設定的前提下，建立可讀回限制的空父群」。** 先對照固定版本的官方 systemd 245 slice／transient manager 與 resource-control 實作、目標 245.4 套件差異及現場有權者能證明的介面／v1 對映。要求實際可不帶 payload 建立或取得專案自有、唯一具名、無成員／無子作業的空 slice；驗父來源與本工作唯一葉／subtree 的 ownership、memory＋memsw、hierarchy、CPU 與 tasks 的**真正**適用位置。CPU affinity 屬性或空群零成員，均不自動證明將來的 CPU／任務硬界。

- **先決拒絕點：** 不能證明真正零 payload（不准用 `true` 或短命 worker 代替）；沒有權限綁定本次 manager／目標層級；必須改祖先、全機 controller、swap、共享 slice、其他服務、在常駐系統設定安裝 unit 或 daemon-reload；僅能等第一個程序出生後才取得有效祖先界；或無法給獨立行政硬額、唯一預約及可回復清理方式。任一項成立或缺資料，就在這個點停，不建立父群、不重新排列資源格、不以另一正控試探。
- **僅在機制、權限和獨立行政上限先被主控另裁之後**，才准一次設定／讀回**空**父群，且只對完全屬本專案的 subtree 操作：保留設定前後／有效值、空成員和子群、唯一身分、回收與收據；未達項分開標 UNKNOWN。保護 F01/F02 原件，不建立常駐服務，不動共享主機或舊研究額。這是空父界查核，**不是 F03**、不啟 worker、舊 guard、任何探針或幾何。
- 這份收據最多只能補上「可能在首個本案程序之前設定父界」這一格。不替代可歸屬共享／cache／kernel、實際程序和 manager、高界 8 MiB 全寫入／30 秒回收、動態載入與原工件身分等其餘正證，不授予搬27件或啟動 A/C 的資格。若無新證據，不再重複這項行政查核。

欄位 `memoryBoundaryFromFirstAction` 不限 cgroup：`memory_partition.strategy` 可選本輪 v1 父群、原 AS 監督／序列子程序、或獨立證明等價的方法。任何一條都須核涵蓋起點、整樹及剩餘 job 增量；新交接選 v1 空父群，不更改原 AS 路徑。

**官方 v245 很早就能否決的幾個例子（不是設定指令）。** 候選採 manager 的 `StartTransientUnit`、job mode `fail`、aux 清單空；只選一個新的單標籤 `.slice` 直屬已存在的根 slice（無內嵌連字號，不隱式建立新祖先）。[v245 slice 的 start／stop](https://github.com/systemd/systemd/blob/v245/src/core/slice.c#L205-L231)本身不 fork payload，但會忽略 cgroup realize 的返回值；manager 顯示 active 不代表所有控制器的實體葉已存在。[D-Bus transient 路徑](https://github.com/systemd/systemd/blob/v245/src/core/dbus-manager.c#L784-L902)和[unit_is_pristine](https://github.com/systemd/systemd/blob/v245/src/core/unit.c#L4660-L4673)也不能代替碰撞檢查：沒有 unit 檔的既有 slice 仍可能符合 pristine，`fail` 主要針對 job 衝突。**在任何配置前**需核新名在 manager 與每個適用的實體階層均無對象／引用／作業／成員或子群；有不明對象就停，絕不停止他人的群。

[legacy 記憶體設定](https://github.com/systemd/systemd/blob/v245/src/core/cgroup.c#L1172-L1210)處理 memory.limit，不能由此證 v1 memsw 已硬限。只有有權管理者、在本次唯一空群的確定葉，才可能另設／讀回 memory.memsw；不寫祖先。CPUQuota 是排程份額，不等於單核 CPU 親和性；空群不能證未來 worker 的 affinity。更重要的是，[v245 的 sibling realize queue](https://github.com/systemd/systemd/blob/v245/src/core/cgroup.c#L2122-L2184)可能連帶使兄弟的控制器被具現。下一輪只查有權看到的 controller 級 metadata：不能證明既有祖先與相關兄弟的 controller mask 已具現、沒有額外擴張，就 **NO-CREATE**，不用讀別人檔案或嘗試設定來猜。若通過事前審查後才另准一次，收據須包含該 invocation、各階層和有效限制、空狀態、停止後 unit／runtime shard／各階層均清除的證明；優先用獨立 transient unit，不採可能留下 runtime drop-in 的長期 set-property。退出／回收只針對身份已證的本單元。上游原碼不是該目標 Ubuntu 修補版、活躍 PID 1 或實際權限的一致性證書。
