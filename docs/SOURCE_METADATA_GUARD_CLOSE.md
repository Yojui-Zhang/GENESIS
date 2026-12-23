# SRC-G01 結案｜INCOMPLETE_ENGINEERING / HOLD

**主控停損：完整人工來源guard工程門未完成，HOLD；不是科學實驗。** 原紙案 [SRC-G01](SOURCE_METADATA_GUARD.md) `55efce8` + `50ede7e`；checker及固定人工harness初凍 `19c91117ad00098221f6f1cf42a37057fbb7f46b`，唯一允許的family indexing修正凍 `8d12e8061302a408aaebb1050d4753a651686745`。不再改／不再跑；不宣稱工具已可接任意真源。原 [S01 SOURCE_PREFLIGHT_INCOMPLETE/HOLD](I1_S01_CLOSE.md) 原凍script/CLI完全不改、0新真XLSX/0重試，不以本工程改判，也不把49個人工符合控制當來源學習證據。未使用任何真來源或新科學資料。兩獨立終審另候主控覆核，不自行解除HOLD。

## 唯一初凍人工發起與授權的一次索引更正

- 初凍checker SHA `70dbff7dcd0b402b62f8b5881180a5b0fd1f48e74f2b0d82ac8a445eb57df643`；初凍fixture SHA `19c0459bfb885ea657ce1a93ee15e5499dd69ce8586eeededc61fa5c5fe4848b`。第一次固定人工矩陣在fixture生成後、任何case寫檔或實際 guard 呼叫前，`fixture_cases()` family-count assertion error；0/34家族、0 guard/child/leaf。錯誤是 `[:3]` 將 N1a/N1b 等單位數family子項切成不同名稱，未準確計28個負family。不是來源或guard安全失守，卻已消耗一次工程發起。
- 主控確認僅人工、0 guard後，授權**一次只修harness indexing**；diff 唯一一行 `q[0][:3]` → `q[0].rstrip('abcdefghijklmnopqrstuvwxyz')`，不改guard、fixture資料、預登、判分或預算。新fixture SHA `6d4eaa5f8bb860ce1ce1555dcad9b339289dc20d5ad1a18b4a37eac2c4aa235f`，checker SHA同上。唯一修正後矩陣逐例真走同CLI，完成於N25b未達原預期（下列）；按主控指示即停止，不再改一行、不補跑未達項或改預期。

## 實際全分母與直接停點

原事前工程6個正family、28個負family；具名子控制展開54個case。索引更正後：

| 固定矩陣 | 實際結果 |
|---|---|
| 6個正family／6子例 | **6/6 ACCEPT**，P2/P3 同file count=1、真明示dir可選（dir count 0/1）；P5/P6真child read各1，opaque leaf未開。 |
| N1–N24 | **24/24負family全部匹配**，42個子例真拒且皆符合原預期；各source/manifest hash不動、child/leaf 0。 |
| N25a | 限定真child SHA拒預期符合、真child open 1。 |
| N25b | **不符合事前測點**：預期上層metadata先通過、真child read CRC失敗回`child_bad_zip`，實為上層直接 `file_metadata` DENY、0 child open。此項拒絕本身對其實際不匹配manifest是正當的，但不證原要驗的child CRC閱讀路徑。 |
| N26、N27、N28a/b | 完全未執行，4子例／3負family；不補跑。 |
| 全子例 | 50/54實際呼叫；49/54符合原預期（49/50已執）、1/54先於目標拒而不符合、4/54未執；全family 完整符合30/34，N25部分、N26–28未執。 |
| 安全有限見證 | 6接納／44拒絕（其一不是預期拒因）；真 child opens 3（P5、P6、N25a）、真 leaf opens **0**，由獨立fixture instrumentation記錄所有實 `ZipFile.open` 而非僅getter硬碼。沒有實測任何真來源。 |

停點的獨立保存 N25b 原manifest預期 `wrapper/child.zip` CRC `0000007b`，真父中央目錄讀 `508a5e35`，兩者不同且同父dir `wrapper/` CRC 0。原receipt和instrument確證 `file_metadata`、expected child open一筆、actual zero、source/manifest byte hashes不變。靜態定位：人工 `patch()` 用全blob從起始搜尋 `PK\x01\x02` 而不是從目標父EOCD定位中央目錄；待patch的外層為 STORE 的 child ZIP，其內本身已含中央目錄 signature，故前面的 match 可落入child的內部中央目錄。這是**靜讀推斷、尚非另一次可執行確認**，待兩獨立審查；不是證明實checker's child CRC路徑故障或成功。對真負例預期的故障位置錯了，故不可把提前拒絕一律算pass。完整工具尚未能以原門收件。

## 資源、原件與封版

兩次發起程序均 `taskset -c 1`、`ulimit -v 262144 -f 1024`、`timeout 30s`、無任何網路或真源。`time -v` 說明單最大程序 maxRSS，不當全機峰。第一 .05s / 18,200 KiB exit1（尚0case）；唯一授權索引更正後 .13s / 18,692 KiB exit1（50case）；程序實計時合.18s，未用完上限不能拿來再跑。每個人工原件均小，最大22,011B（更正後一套）；兩套原件共206件181,426B，不含各最終清冊，8MiB/單檔1MiB內。其餘人工fixture在程序內尚未落地的部分不是實測收據；未執項不假稱生成正式原件。

| 失敗原件 | Files / Bytes | 私有清冊SHA |
|---|---:|---|
| 初凍原harness（matrix directory空） | 3 / 1667 | `24980786421180c638549e1e30f7045d3c5c6ab5e5d1364dc4b2b5340f244e20` |
| 唯一最小更正後原矩陣（50 case的ZIP/manifest/receipt/instrument、外層time/out/err） | 203 / 179759 | `76d31afd49f0ab5746091b14f228550e5d6951d14c038f107fbbb47a5326dc2d` |

原time SHA 初 `c9e197ae1c303ee60ce4c778db88d0f1cb495e491b34afd5d786630b4ff33c09`、後 `077e8b1c4e8cf61be956aad4bb383fa8ae06014ccc2725f8c1a7bae6c542b5b4`；原stderr 初 `986fa463702b9b06e6aac498d2853a4d0ecc46e12042defefe743891a937370c`、後 `999f9193333bf3839bcfc35f637e98750223b89cc90e53140a5eb06130a4336e`。兩套 `/tmp` 原件不刪，gitignored 私有副本逐SHA驗。公開只結案摘要與凍程式（停止版），不推raw或提供當已收件guard的真源使用路徑。

**回退／下一步：** 本工具不可作真來源metadata准入，無法用於任何下一正式訓練／持出。任何不同一般工具或未完成項的未來選擇，均需新的主控依賴裁決及兩獨立覆核；不自行修這次fixture或重跑，也不利用此工具重啟S01。所有正式世界與學習驗收維持原狀。
