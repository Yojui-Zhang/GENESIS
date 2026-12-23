# GP 窄域來源工程｜固定人工矩陣（P2-only，任何真source禁止）

接續 [來源紙案](I1_GP_SOURCE_PREREG.md) `cb7c3bd` 與 [獨立固定真metadata](I1_GP_SOURCE_MANIFEST.json) SHA `394f5f965c6076baa6ed273f8c37618968420ea121ce96e0b820e05c20696e06`。兩審及主控只批准獨立小規模 **P2人工**，P1 Library／真transport、真source中央目錄、任何NPY都未准。不得讀真GP、修改或重用S01/G01未收件程式。此窄域只支援指定六個GP NPZ的5 exact STORE regular leaves以及指定outer7 transport items；無通用ZIP recursion。人工測試可用相同**名字/格式**但小型人工 opaque bytes 與隔離manifest，不是物理值/真科學或真官方hash。正式CLI只能使用紙案已封真manifest的固定SHA。

## 固定 case IDs（2允＋35拒 =37個，無family推數或子例）

所有人工 source/manifest input先生成；獨立簡單 fixture-only precheck按原 raw bytes/中央欄位/size/hash逐case驗期望故障層與-或唯一欄差（**不調用checker、不試跑**），並明示比較如下case IDs。源pin類負例只改指定預期pin；元資料負例用前一合法人工基本檔之exact leaf期望而重新封該人工root真SHA/MD5/bytes以到達觀察層（不是從待驗root自報葉期望）。所有case fixture真正一致性驗未全過、分母不符，即不開始人工 checker；保原件，不修補後重試。須同一次全37人工矩陣，若任一不符合立即停損；未執者計在分母，不刪或追加。預登的拒因為穩定語意code，而非Python traceback。

| ID | 真人工故障／正常，只允列明opaque開啟 | 期望 |
|---|---|---|
| P01 | 六根原始小型人工NPZ，各五exact flat leaves、STORE flag0/system3/ext01800000；全NPY 0 open | ACCEPT_Flat |
| P02 | 人工outer 7 exact entries，method8 flags2056 system0 ext0；只six NPZ opaque member opens，MANIFEST.TXT不開；各stream實bytes/MD5/SHA/EOF/CRC | ACCEPT_Transport |
| F01 | 額外實零byte directory entry | `directory` |
| F02 | 多一regular leaf | `file_set` |
| F03 | 少一指定leaf | `file_set` |
| F04 | 重複同名指定leaf | `duplicate` |
| F05 | 追加另一大小寫拼寫同leaf | `alias` |
| F06 | 一個expected leaf改成nested path | `path` |
| F07 | 一個expected leaf改成父層路徑 | `path` |
| F08 | 同名leaf標symlink | `flat_type` |
| F09 | 同名leaf標FIFO/special | `flat_type` |
| F10 | 同名leaf標DOS dir bit（非尾/） | `flat_type` |
| F11 | 同名leaf中央加密flag（預先從唯一根EOCD定位） | `flat_format` |
| F12 | 同名leaf改非STORE DEFLATE | `flat_format` |
| F13 | 同名leaf資料bytes length改（STORE原/壓縮size及CRC隨之） | `file_metadata` |
| F14 | 同名leaf同size、只改真負載CRC | `file_metadata` |
| F15 | 同名leaf只改中央compressed_size | `file_metadata` |
| F16 | 同名leaf中央宣告file_size>13MiB cap（小fixture，不產大payload） | `flat_cap` |
| F17 | root expected SHA錯、其它定值不變 | `root_sha` |
| F18 | root expected MD5錯、其它定值不變 | `root_md5` |
| F19 | root expected bytes數錯、其它定值不變 | `root_size` |
| M01 | 原manifest JSON同object重複key | `manifest_duplicate_key` |
| M02 | 人工manifest六根list中重複root身份、漏原必需 | `manifest_names` |
| M03 | 人工manifest五leaf list重複name、漏原必需 | `manifest_names` |
| M04 | 人工manifest完整bytes，但外部批准的manifest SHA錯 | `manifest_pin` |
| T01 | outer額外regular項，先全entry拒、0 member opens | `file_set` |
| T02 | outer缺指定NPZ，0 opens | `file_set` |
| T03 | outer重複root name，0 opens | `duplicate` |
| T04 | outer某root中央format flag與exact值不同，0 opens | `transport_format` |
| T05 | outer某root的central CRC vs獨立manifest不符，0 opens | `file_metadata` |
| T06 | outer wrapper完整但期望SHA錯，0 opens | `transport_sha` |
| T07 | outer合法精確metadata（邏輯人工manifest已先固定），首個預定NPZ原bytes長度一致但實SHA/MD5與人工原根pin不符，應stream一次再拒；MANIFEST及後續root均0 | `root_sha` |
| T08 | outer首個預定NPZ central CRC人工變更，expected transport CRC也事前明確改為該值但payload及真根pin不變；上層全一致，真stream讀一次由ZIP CRC失敗拒；其他root及MANIFEST 0 | `transport_read` |
| T09 | outer一根central宣告file_size>64MiB（小fixture），0 opens | `transport_cap` |
| T10 | outer額外目錄entry，0 opens | `directory` |
| T11 | outer一根改nested路徑，0 opens | `path` |
| T12 | outer同名root標symlink，0 opens | `transport_type` |

人工建構其他所有guard條件據獨立baseline保持；`P01`驗六根30 entries，`P02`六個opaque opens。`F01`–`F19`及`M01`–`M04` **真 ZipFile.open 數0**（每案instrument實監護，任何self-reported leaf0不能替真open日志）；transport拒例T07/T08只允指定首個opaque root各1，其他T*全部0。故全pass預期共有**8個transport NPZ opaque opens、0 MANIFEST、0 NPY、0真source**。

## 根中央目錄人工修改限制

優先 stdlib `ZipInfo/writestr`產生人工字節／型別；為表達官方outer format的非seekable data descriptor+UTF8 flag2056及exact ext0，或人工破損flag/中央size/CRC需修改欄位，只由人工archive最後固定無註解EOCD22B（驗sig、單disk、entry數、central size/offset及中央end=EOCD）逐項走root central entries、核exact目標basename與entry長度、該central記錄/指到的local header offset和實local name；只改指定欄位，證前後bytes差只在目標位置，另用stdlib `infolist()`獨立讀回確認真正故障層、未改其他entries。**嚴禁以 `bytes.index/find(PK…)` 搜尋 magic**，尤其STORE嵌套來源中inner signature可能先出現；不接真GP archive及header。若synthetic外部format生成自身不合或任何fixture故障證失敗，未跑checker即停。不需也不得真open人工NPY leaf來證內容；已知人工payload來源bytes可算hash/CRC，metadata對照與profile預期可據此在建構階段封定。

費用：單CPU30s、256MiB AS、人工fixtures合≤2MiB、原監護/收據小型私有（每檔≤1MiB，總≤8MiB），無GPU和真source。實際一次固定矩陣前程式、測試、這張表及pin封SHA；保全任何建構或checker失敗及未執case；不為了取得通過調guard、fixture、門或重試。雙末審之前禁止P1真正搬運和本機真metadata預檢，更不得進P3。
