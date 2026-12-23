# GP P2 窄域 metadata-only 人工工程凍結（37/37，待獨立末審）

**只完成不相交人工工程，0 真來源。** [來源紙案](I1_GP_SOURCE_PREREG.md) `cb7c3bd`、[獨立真來源metadata pins](I1_GP_SOURCE_MANIFEST.json) SHA `394f5f965c6076baa6ed273f8c37618968420ea121ce96e0b820e05c20696e06`、[37固定case IDs](I1_GP_SOURCE_ARTIFICIAL_CASES.md) `9203a77387bc849ebd3836cd709ffdfb97779242`。實際執行凍版 `322cc710b7469c18e15ad3f39be9acc300fecd88`。不變原S01及SRC-G01停止點、不用其未收件工具，**這個窄域人工已過不等於真來源、真NPY、科學模型已准或通過**。P1合法Library搬運／真transport及真六NPZ中央目錄核對尚未放行；本機未materialize此raw、0真source open、0NPY headers/values、0模型/科學。雙獨立末審及主控各階段恢復前，以下只說明工程接口，不啟動。

| 檔案 | SHA-256 |
|---|---|
| `scripts/gp_source_admission.py` | `88fd71f7f32e79651c4861ddc25c9527c5bb5949f27c09f6cb17efb735e2b405` |
| `tests/test_gp_source_admission.py` | `8cac991a2c2b32c3a20375f22ca7bd1142524b372e6fc28b3d01c440c0e25c41` |
| 原37case表 | `6800c22d2e274afee77a146d63420c28363bf2ab2905eb847edf06c4ed4a32cb` |

全stdlib Python，無新安裝/依賴，非通用巢狀ZIP工具。Production CLI僅兩模式 `transport`（唯一真source outer 固定7 metadata，先全項核完再 stream六個opaque NPZ bytes，以exact原MD5/SHA/size/真CRC/EOF及output重新hash驗；388B MANIFEST.TXT只核中央目錄，不decode）及 `metadata`（指定六roots的raw SHA/MD5/bytes，exact5 flat leaves，rawname/size/comp/CRC/system/type/attr/flags/compression逐欄精確，0 NPY opens；不允所有directory/nesting/alias/extra/duplicate或特殊型別）。Production硬帶上面固定官源manifest SHA，不接測試候補manifest或任意網址；預期6名字／fixed split/id/名義數/30leaf metadata JSON duplicate keys拒，cap/安全fail closed。沒有可打開 NPY 的資料解析邏輯或模型入口。將來親手准入 NPZ body/header 需要另授權以本同一checker／manifest先核准，不另寫相異集合檢查；本工具不證明中央宣告CRC等於payload CRC。transport階段真六根全byte hashes可證Opaque原件一致，但inner NPY尚未讀過。

## 人工必先建例，實際唯一全矩陣

不相交小型 artificial opaque payload（使用GP同固定檔名/format但與真GP bytes不可混）由 stdlib `ZipFile.writestr` 產生。為人工官源outer format及人工CRC/flags等故障，凍test以無註解唯一有效root EOCD逐項定位root中央目錄及確切名字+local offset/name，證完整central end與已知欄位修改範圍、前後raw差。**不搜尋PK signature**；這避免原G01 nested patch定位缺陷。`patch-evidence.json`保留指定欄位 old/new、真正root中央offset/name/local與前後SHA。所有37 case IDs全顯式固定；先全fixture構造及獨立simple `zipfile.infolist` 證真正fault層、預期欄差及實分母；construction開檔instrument在這段之`read`任何被要求即拒，實0。建例receipt完成37/37、artifacts342,323B（不含本建例receipt），確認沒有 checker 試跑。才唯一正式工程矩陣。所有source/manifest original raw source pre/post hashes比對，沒有使用真來源持出結果改 fixture、checker或評分。

| 固定組 | 完整結果 |
|---|---|
| P01 | ACCEPT，實人工六NPZ／30 exact metadata leaves；`ZipFile.open` 0。 |
| P02 | ACCEPT，實6個預定opaque member opens（順序training、validation、iid、transfer1、2、3），六root output全SHA同原人工pins；MANIFEST.TXT與所有NPY 0 open。 |
| F01–F19 | 19/19 具名人工負例以預期拒因拒絕，包含合法空目錄也因窄域原format拒、extra/missing/duplicate/alias/nested path/symlink/special/DOS、flags/method/CRC/size/cap、root SHA/MD5/size pin；0 member opens。 |
| M01–M04 | 4/4 錯manifest（duplicate JSON key/roots/leaf list/wrong manifest pin）在預定拒點，0 member opens。 |
| T01–T12 | 12/12 transport負例預期拒，所有事前錯entry/pin/type/size先阻；T07原根opaque實讀後SHA拒、T08根中央CRC故意置錯且獨立manifest故障層已核，stream真CRC讀拒（均只開training第一根1次）。 |
| 合計 | **37/37**：2 ACCEPT、35 DENY（拒因全按事前）；8 true opaque opens=6+1+1，**0 NPY、0 MANIFEST leaf opens**；所有人工inputs source/manifest hashes不動，0處理真來源。 |

實際一次 `.15s` 壁時、maxRSS `19,848KiB` exit0，`ulimit -v262144 -f1024` (256MiB AS/1MiB人工檔)、taskset單CPU、timeout30s。Fixture原件≤2MiB；全部矩陣file 461,854B（不含summary），全部tmp原件201件501,844B（不含持久清冊），最大38,050B；所有在 cap內。time maxRSS只代表這個程序峰，不冒稱整機。只有這一次完整人工，不反覆換fixture或調門。

原件 `/tmp/genesis-gp-artificial-xwNZOeCE` 及 Git ignored 的私有副本 `runs/private-world-receipts/gp-artificial-xwNZOeCE`，逐原件SHA比對，0700 dirs、0600 files，original不刪、不推raw。總私清冊 SHA `3937146e9be5e0b1b4feb73c6e6cd9cd5954907154ff4338287c49a045bf83b3`，201件501,844B；正式人工摘要 SHA `3c8ac286f1bcafb98f361025b5bd82377cef6583c38259e70dd40653a4732046`；建例收據 `6db920b38e7aa00bd0f909e6dc387e837f94d18d388c30ac24a137b58a8c968c`；patch evidence `617917f34ca31c6df3f146fabd54fa062587d093b4564c6e6d0448e30d6ce365`；建例實read audit `e422e3c7bbb22bf26f446bcff6f9cd5e81e3ad58128e7d81420a5eeb62d86fc2`。真stdout/time SHA `0ab7954f9204e0174b8872d0712f1b4b537d71d0ed4c04c04edf7888bf351681`／`3064026228f9313eb23ab2170b4e0dd8addc7e41875d63ef19928adbf0c962fb`，stderr空。此receipt可由兩獨立者唯讀核37人工、EOCD patch精確根記錄、fixture故障及八實open，不需重跑、不需看任何真檔。

## 待獨立批准的後續接口（目前禁止執行）

P1主控可獨立權限處理合法Library本機materialize，auth成功後給 exact已驗 wrapper path；此工具不處理Library或網路。使用以上同原程式、固定manifest，主控另行明示允許 `transport`，新 gitignored output path不得既存，外層受託控制256MiB AS、單CPU、120s、檔限64MiB（官方最大root63,841,350B，原已存在wrapper≤100MiB；非人工1MiB檔限，time/stdout/stderr及metadata收據仍小）；source+根+暫存合≤384MiB硬門。遇不符立即停止保存，不嘗試重抓/source改名。此時絕不開inner NPZ central或NPY。

```bash
# 唯有主控明示P1 transport後，$WRAPPER=$實際核准已傳檔，$NEW_ROOTS=全新受託私目錄
(ulimit -v 262144 -f 65536; taskset -c 1 env PYTHONDONTWRITEBYTECODE=1 \
 /usr/bin/time -v -o "$T/transport.time" timeout 120s python3 -B scripts/gp_source_admission.py transport \
 --source "$WRAPPER" --out "$NEW_ROOTS" > "$T/transport.out" 2> "$T/transport.err")
```

P2真metadata gate只有P1收據、人工工具末審及另明示批准才可依同checker實際掃真六root中央目錄（source-before/after SHA、官方MD5、30 exact entries，0 NPY）。此為另段單CPU60s/256MiB、metadata output每檔≤1MiB，不傳讀命令進模型：

```bash
# 唯有主控再明示真metadata gate，$META_OUT=另一全新受託私目錄
(ulimit -v 262144 -f 1024; taskset -c 1 env PYTHONDONTWRITEBYTECODE=1 \
 /usr/bin/time -v -o "$T/metadata.time" timeout 60s python3 -B scripts/gp_source_admission.py metadata \
 --source "$NEW_ROOTS" --out "$META_OUT" > "$T/metadata.out" 2> "$T/metadata.err")
```

真metadata即使未來能通過，也只狹義來源資格、不是允NPY或資料列解析。P3需原紙案另准source header/schema/units/timing後續，不解鎖任何test／科學train。**截至本工程收件待審：0真GP／0NPY／0科學，S01、SRC-G01等原HOLD不動。**
