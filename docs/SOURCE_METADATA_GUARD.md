# SRC-G01｜一般來源 ZIP metadata 准入：檔案／目錄型別與巢狀安全（紙上預登）

**狀態：紙案ONLY，待雙獨立審查及主控批准實作。** 直接依賴 [S01 結案](I1_S01_CLOSE.md) 的失敗教訓：合法明示空目錄與實資料 file 的型別／集合不能混為一談；同一份精確來源的實際中央目錄須在凍正式程式前用**同一可重用 checker** 唯讀預檢，以防先前純file人工 fixture 漏掉真实包裝型別。這是通用來源工程，不是新的真物理／shared learning 實驗。**不改 S01 frozen script/CLI，不開其任何 XLSX、不訓、不重跑／換名恢復 S01**，不把此工程結果補作其正負科學收據。也不改原 L07 等停止點、正式 AL/M1/M2 或個體能力。

## 1. 一個小可重用接口、語意及威脅邊界

新獨立 Python stdlib工具（不引入新框架、不改既有訓練器）。只接受本機受託提供的明示 byte-bound ZIP／JSON manifest，**不取得URL、不下載、不extractall、不執行內容、不open任何leaf**。可對 exact manifest（獨立SHA封）取得 metadata-only admission receipt；純查核非正式data decode、授權或整個資料使用證明。源檔為受託的無修改副本，前後逐 SHA；不宣稱惡意同UID攻防或讀期間強鎖，原始ZIP hash使資料後續解析須重新核同source。拒絕不代表整個ZIP必為惡意，僅不可在已登記契約下准入。

每容器有 exact `files`: 唯一 canonical 相對path → `{bytes, compressed_bytes, crc32}`（預期regular-file central metadata，大小允合法0）；另 `optional_dirs`: **事前列明的唯一可選 directory path 集合**。此處「可選」只意為該目錄可以無明示entry（由其檔名父路徑隱含），若存在則不得重複、必安全真dir且必bytes/compressed/CRC均0；可有一個或數個逐名聲明的祖先目錄，**不可把所有dir自動豁免**。`optional_dirs=[]` 表示不許任何明示目錄。目錄需是至少一個預期file的嚴格祖先（有後續分隔 `/`，非單純prefix），拒孤兒、歧義dir／file alias。manifest 原始 bytes 先由外授SHA綁定，JSON任何同object重複key均以 `object_pairs_hook` 拒，再檢list中路徑/型別。manifest 本身有錯（重複/不合型別/負或越界尺寸、CRC格式、dir沒有預期檔、file與dir同名／file成另一檔祖先）在查核前即拒；不能從實來源內容臨時白名單新增dir。列明 `children` 僅為上層 `files` 中顯式允作巢狀ZIP容器的子路徑，各子有本身 SHA 和自己的同規格 manifest；未列 child 的所有 regular file 為 opaque leaf，即使名字以 `.zip`/`.xlsx` 結尾也**不得開啟**。根 archive SHA 及 trusted manifest SHA 由操作者明示核對，不能以來源自報改期望。

**全entry安全檢查（先每筆 raw，再決定型別，不先filter dirs）：**

- exact canonical 路徑採保守 portable ASCII（逐段 `[A-Za-z0-9_. -]+`、非空、不得首尾空格/尾dot、逐段不等`.`/`..`；拒 Unicode／裝置保留名（以首個dot前stem判斷，大小寫無關，CON/PRN/AUX/NUL/COM1..9/LPT1..9，含 CON.txt/NUL.ext） 及特殊控制字元、NUL截斷/filename與orig_filename不等、絕對/drive/colon/backslash、`//`、dot segment、相對父層）。僅dir末尾一個 `/`；file不能斜線尾。來源若需更廣原字集另預登，禁止 normalize 成另一合法檔名再接受。檔案集合／目錄集合 exact case-sensitive matching；所有去末`/` canonical path 以 casefold 另做 alias/重名檢查，沿所有隱含父層亦拒大小寫衝突與 file-as-directory；POSIX file/dir type 與 DOS dir bit 矛盾必拒。ZIP INFO raw entry 同名重複（包括dirs）必拒，metadata manifest以list解析再判唯一，拒用 dict覆蓋duplicate。禁止 symlink（從 mode 類型核）及特殊 file type，禁止 encryption flag，directory有語意真標記：標準尾 `/` 且 POSIX S_IFDIR 或 DOS directory flag，無regular/symlink或其他型別矛盾；沒有足證的假dir拒。regular file允许 POSIX S_IFREG 或0-type的常見ZIP regular（無DOS dir flag，非symlink/special），矛盾拒。壓縮限 STORE/DEFLATE，其他方法明拒。對 `optional_dirs` 的每筆，file_size/compress_size/CRC全0，若一般合法 deflated empty dir 的 compressed bytes 非零，**本窄契約仍拒**，不替正式實驗猜測調整。
- `files` 的每筆 `ZipInfo.file_size/compress_size/CRC` 與 manifest逐字對應，路徑/集合全等，無多一個未列 file/dir，無少必需file；dir存在集合⊆明示允許集合，不計作資料檔。不把目錄metadata當label count，不以檔名推實內容。
- Caps 事前固定於工程 fixture：每個容器 file+dir entry≤64，深度根+1子層（不能自動沿副檔名遞迴），任何單一容器 declared direct uncompressed總≤2MiB、archive bytes≤2MiB、單筆 file declared bytes≤1MiB、累計實解包**僅明示child container bytes**≤2MiB、<=4 child容器；不把children所有leaf宣告值重複當真讀byte。源sha hash 讀整壓縮 archive不是解碼leaf；如需另一預算的真來源須事前另登 bounds。
- 根 先查SHA及整preflight manifest，逐全entry核完才允許 `ZipFile.open` 指名 child archive（僅此例外，只讀 declared bytes+1 上界，核exact長度/EOF/ZIP reader CRC，隨後真child SHA，不使用其他path），以記憶體BytesIO讀child中央目錄，重用同一checker。不得 `.read`/`.open` 任何 leaf、目錄、README、XLSX 或其他data row 文件；ZIP malformed central/child bytes/超cap整體拒。收據記只允child的真open log、root/child各容器完整metadata、file/dir set、相對階層、逐name size/CRC、declared/uncompressed計數、root/manifest/checker SHA，通過/拒及具體原因。負例即使前一個child已查也不宣告 root通過。以工程 instrumented leaf-block（記任何 ZipFile.open 真呼叫，錯誤呼叫為硬FAIL）證資料未開。只檢中央目錄宣告值及非row容器的真digest；**不證leaf local header/內容CRC已實讀驗、不證資料列合法性、資料真值或後續無解壓炸彈**。未來合法解析仍需相同 pin、bounded read、CRC、schema/時序等獨立門。這不是一個新的通用攻防平台；不自動改既有 reader 或默許新包裝。

## 2. 固定不相交人工矩陣（不使用 DGLTPS/S01 檔案或實值）

由獨立新人工ZIP byte fixture 造可識別零值目錄與 leaf opaque sentinel；不用既有 S01 人工來源/任何真source XLSX。每 case 具名expect `ACCEPT` 或 `DENY`（拒的原因類型先列，非特定 Python traceback）。一次小工程 validation 執行；若出現硬FAIL保原件與門、不追加正式科學資料。實作前雙審確認矩陣，非主控批准 science。

| 類別 | 固定 fixtures／必要 gate |
|---|---|
| P1–P6（6允） | P1 平面exact files 含合法0-byte **file**、不含dir；P2 宣告optional parent `/`但只隱含路徑；P3 同 exact files+同manifest 真explicit zero-byte directory；P4 兩層明示 ancestors均列明、其中一個可缺；P5 根wrapper真目錄、只開一個明示 child ZIP，其本身含真dir及opaque葉；P6 根無顯式dir、child有合法隱含parent，另一未列child的`.zip` leaf 須完全不開。 |
| N1–N6（6拒：精確集合/屬性） | N1 extra file；N2 missing file；N3 同name但 central file size 不同於manifest；N4 壓縮size不同；N5 CRC不同；N6 明示未列dir，即使0B且有file後代。 |
| N7–N12（6拒：型別/dir） | N7 允名dir帶非零data；N8 0原bytes但deflated empty compressed非零；N9 允名dir宣告CRC非0（人工central patch）；N10 尾`/`卻實regular type無真dir，或POSIX/DOS相矛盾；N11 symlink entry（同期望filename）；N12 file尾無`/`卻標dir/type。 |
| N13–N20（8拒：歧義/安全） | N13 duplicate file（含重複central entry）；N14 duplicate directory；N15 parent traversal；N16 absolute/drive/colon/device stem（各子負控）；N17 raw backslash；N18 path `//`或dot段alias（其中各一代表，合一case內兩子檢）；N19 casefold alias的檔名或祖先（含一大小寫父層變化）；N20 directory/file同 canonical path 或某file又被當另一file祖先。 |
| N21–N28（8拒：manifest/限制/巢狀） | N21 optional directory無任何expected file嚴格後代；N22 manifest 重複filename及同object duplicate key（兩種不能覆蓋）；N23 加密flag人工central patch；N24 declared直層展開或entry超cap（不解碼leaf）；N25 outer child bytes真SHA不合；N26 child exact file/dir metadata不合；N27 child不是可開ZIP；N28 `children`未列file或超depth（同case內兩負控制）。 |

另每個拒例總是輸出可歸屬receipt、源/manifest bytes前後不變；任何拒例在解碼leaf前發生，硬門「leaf opens=0」適用所有6正/28負。僅P5/P6及涉及明示child的負例允有已登記child-container真open且上層先過；錯child SHA 必在child解析之前拒；壞上層不能先開child。測試不故意用 P3 原 S01 命名或資料、內容值無研究含意。正例2/3利用同容器manifest（root archive SHA因bytes不同各自明示）證明明示空目錄和隱含路徑可合法等價而檔案計數相同；不能以盲忽略dir或只通過人工flat ZIP取得通過。所有負fixture、部分輸出留原件；可測多子條件設於同具控制，不增加科學分母或重開原事前資料。

## 3. 交付、費用、原子停止與未來准入

工程預算單CPU、單次全矩陣≤30s、256MiB AS、各檔≤1MiB、全部新增私有 fixture/metadata/receipt總≤8MiB（不生成大leaf；超cap用中央目錄宣告去測，原件仍小）；`time -v`與真檔案大小、實際child open count逐例、leaf=0 獨立監護。文件與工具提交研究分支，原始實fixture和原不通結果私存SHA，受限簡單 CLI 需要 expected manifest/source SHA 而非任意解包。允先人工單元修 bug 而非啟任何真source確認；完整工程 gate freeze後只1套固定矩陣，若不符整體HOLD，不以刪壞例或放寬安全規則當pass。

將來另核准的真source要在**正式實驗凍結／模型實碼開啟任何 row 之前**，用完全同版本 checker、實際欲用 archive bytes、已知 manifest（含其實際可選 directory 路徑、child SHA、scale caps）進行真中央目錄 metadata-only dry-run。固定 source/manifest/checker/version/全部entry、合法file count和實dir count、child open/leaf0及reject reason收據，獨立核source bundle及真reader後方可凍實驗；正式phase須用**同一checker及同一manifest語意**重核這些pin及原exact metadata gate（不可另抄不同集合檢查）、再依各題另授合法member decode。只讀meta不能代替格式/資料 schema/真標籤/時序等後續准入；前置拒即不耗真模型訓練機會、不根據真分數調規。**此處不啟任何 S01 真source 或重跑 S01 frozen guard**；此前post-stop metadata已固定，本題新工程只相異人工。故即使 SRC-G01全工程通過，原 S01的0訓、0持出和SOURCE_PREFLIGHT_INCOMPLETE/HOLD永遠保留，並不自動授權同樣實驗的新名、下一真資料或修改現有CLI。任何新科學題仍須主控、兩獨立審查另裁。
