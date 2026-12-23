# GP 獨立來源 P1/P2｜真 transport 與真中央目錄收據（非資料／科學驗證）

[紙案](I1_GP_SOURCE_PREREG.md) `cb7c3bd`／[真來源期望 manifest](I1_GP_SOURCE_MANIFEST.json) `394f5f965c6076baa6ed273f8c37618968420ea121ce96e0b820e05c20696e06`／[37/37獨立人工工程收據](I1_GP_SOURCE_ENGINEERING.md)。人工兩獨立終審GO，P1已獨立終審GO；P2雙獨立終審及主控均 **ACCEPT_METADATA_ONLY**（六根／30葉／270欄，未自行授P3）。兩次真程序僅依法串流官源opaque檔案及中央metadata，沒有開一個 NPY member（包括 training、validation 及四個test的 header/values），0資料列、0模型、0訓練及0科學。原 S01 frozen source gate 與SRC-G01工程HOLD仍原樣，不修改或重試。

## P1 唯一真 transport

主控透合法已取得Library原件，在專屬私有本機父目錄materialize官方 exact `Edmond_GP_selected6_official.zip`；原92,230,575B與 SHA `871bb864ace3782ed3e590f38770b5ba20a79fd4cb9e5d892384f7fbf5c56ad0` 相符，源檔regular 0600，不在研究Git。原source bundle transport外ZIP exact中央七項每欄與 [固定manifest](I1_GP_SOURCE_MANIFEST.json) 相等（含不開的388B `MANIFEST.TXT`）。此階段批准後只一次使用原凍CLI `322cc710b7469c18e15ad3f39be9acc300fecd88` script SHA `88fd71f7f32e79651c4861ddc25c9527c5bb5949f27c09f6cb17efb735e2b405`，在全外entry核對後串流原NPZ opaque bytes，不進inner ZIP。獨立外 `ZipFile.open` monitor強制及實證原官方順序：

| 實際外member順序 | Bytes | outer真CRC32 | 原官方 MD5 | 真落盤 SHA-256（及獨立全檔post-hash） |
|---|---:|---|---|---|
| GPs_training.npz | 63841350 | e24338b5 | cbaaaa13646f4f57c74c0860be82c4a8 | `431fd3f581b89b7487c2d01327385408e8287e7d2e2eb0780ba433cb4939fec5` |
| GPs_validation.npz | 5041350 | 63edebdb | a823cc5dd2dec54debe30e006225ec7c | `b3c32a95b7e11b0aad9074a1a3f5fca74a5471e3b6cce25572782938631528db` |
| GPs_test_iid.npz | 15121350 | c2df5d64 | b6e276717c17b3ded833cb182ef918d1 | `6f71ef897e1d24e18ef9c033bbb9452382b08e2f1cff5b6cc20a1834e27af81b` |
| GPs_test_transfer_1.npz | 15121350 | 1f3c5ea5 | 240ec2eae23b9fb1a45a3c2a84ad924a | `9b1de7a69f6dbb4792441415c3d69755ec80535a392fd64fce556cc7270f286a` |
| GPs_test_transfer_2.npz | 15121350 | 7fea8bfd | d9aa845a7f03f2843a65a7279d39364d | `726efa43d2965f9334f410a096b064de746cff9c840bfa5239fbbfcff16bcc32` |
| GPs_test_transfer_3.npz | 15121350 | d995e744 | 11a7a1e6555f5ed1d63b4335e7ac9163 | `2b03e0f2326d389c2c96d99c38b8e9e553df5c13fd7468430f87b1023e3470c6` |
| 合計6真外member | **129368100** | 六真CRC均同 | 六同 | 六同 |

6/6 bounded stream讀length+EOF、真outer CRC/完整原MD5/SHA及寫後hash一致，前後原wrapper hash一致；另獨立逐六roots整檔opaque rehash全與官源同，非source member data decode。外monitor log13 events（6真attempt→6真returned + end），所有attempt皆同授權wrapper及固定次序，0 `MANIFEST.TXT`/0NPY及任一內部zip central。兩審獨立確認P1；不是把外CRC當內NPY的真CRC，尚不可當header／shape／physical source資格。

- 2.18s單CPU，time maxRSS22,636KiB exit0；120s/256MiB AS/64MiB每root file cap內。官方wrapper+六根raw **221,598,675B**，同私有源目錄含P1小原件真221,611,986B，384MiB cap內（raw不再製作額外副本、不改原Library）。
- 原P1 transport receipt實5,089B SHA `6d4883c0f96a0b64e400c7363d74d0b1431d742a7ff2f3cbde96e19c513bb7c7`，獨立真open audit `3bd3e98bbcc8a14df48675678203d3cbf5f936a27ac36faeeefb3f073030e29b`、summary `ee6c1f20c6ba4ef00d5fbe387dde44ac12afd44a90b57b3882cc43fe571f5a54`、獨立opaque-file post rehash `d5276c4affbc47ffc94ea0db20e7ddc198d8eb135678f9f4451ee3945cc3d7a4`；小原件8件13,311B逐 SHA驗私清冊 `ae8a28ca098ca607f1160d0296634c03fec9db8f2e4be107c53c49c3a94b6c8c`，Git ignored。真原件保留，不推 raw / 複製無關個人資料，不用其他來源救分。

## P2 唯一真flat metadata-only

在P1收據與凍版pin核正、主控明確另准後，先 source directory**真恰6 exact NPZ+P1 receipt**（regular0600、專屬可信0700父），不打開外面任意檔；再次用同凍CLI `metadata` action及同規格manifest。另獨立監護在任何 `ZipFile.open()` 真呼叫**之前**硬拒所有member open（不是只報design-zero）。真log只 start/end、0 attempt，故0 member/0 NPY header/0 NPY values。六根均做raw SHA/官MD5/size前後核。每根5 exact中央目錄regular STORE leaf，依 [固定expectation](I1_GP_SOURCE_MANIFEST.json) 實30 leaf×9 metadata fields（name/rawname, bytes/compressed bytes, CRC32, method, system, attrs, flags）獨立對已存receipt比對270/270，0欄差、無dir/extra/alias等。這只核中央目錄宣告CRC，**未取得header/payload真CRC或任一數值，不冒充真資料完整解析**。原來源6根、4 test與validation均保持未開內部。

| 真程序 | source counts | 實核與費用 |
|---|---|---|
| P2 | 六roots，30 leaf metadata，0成員讀 | 6 SHA/MD5/bytes前後同、270/270 metadata；directory前後相同；單CPU1.00s、maxRSS19,032KiB、exit0，60s/256MiB AS，每metadata file≤1MiB。 |

真 metadata receipt 13,604B SHA `fe0646ea7e0ef245778e8b0a80ee4bc1dadd9a658e832ae1060da398bf694717`；open audit `28aeb5f32c7b9c20ac0c846dfdd2566b03dd3f049f8d5f3b6d5f2ab3ca6121a9`、summary `05c8b8bdee026bd856332789ef179fb073cb78f47fe50f3fcdcfdc049b05cf1c`；post metadata 全欄比較（只讀收據和預封manifest，未重開任何NPZ） `1f5bb0bc4409ddbec1659a40e787dc4b462e798a27683f7cf050bbda78de0d2d`。8小件20,810B，逐 SHA驗私清冊 `ec4936fa18f31f5d4f7e69af52e56c92a703bd8bed8b26c38bbe3824970d8a7b`。P1及P2小證據合16件34,121B（不含兩最終清冊）；全部原source目錄總221,632,796B含小原件，6個原NPZ與真wrapper保持不變；均小於限制。time maxRSS是各程序最大，不宣稱整機資源峰。完整 P1/P2 各一次，不將成功重跑。

**停止線：** P2真metadata結果兩位獨立終審同意僅metadata准入，只有另明確裁決與新P3事前協議可准 official training-only NPY member header/payload資格；本文件不授其寫碼、真header或真數值，validation與四test仍不得開。沒有資料模型、science驗收、原權威或個體能力新證據。S01/G01等HOLD原樣；不改原freeze或main。
