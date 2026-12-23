# I1-S01 結案｜SOURCE_PREFLIGHT_INCOMPLETE / HOLD

**兩位獨立終審及主控裁決：SOURCE_PREFLIGHT_INCOMPLETE / HOLD（科學問題未執行）。** 不接受任何共享、獨立、消融或成熟方法的物理資料優劣結論。原候選 [紙案](I1_S01.md) `82f4b9f` + `119a02f`、[工程凍版](I1_S01_ENGINEERING.md) `8be3f25d41979a66528d8e9f859b6a0153980946` 完整保留，**不得修該凍版後補跑、更改分割或改名重啟 S01**。架構規格 AL-1.4 §5.1 的真觀測共同參數學習證據仍缺；不移動正式 M1/M2、G4/GSC、I2、First Mind 或 First Genesis。其他既有停止點保持。

## 唯一正式 TRAIN prep 的實際結果

雙獨立工程末審+主控批准只四個已固定 train。從乾淨獨立研究分支，script SHA `010ba812aaed6060394086f5040aedf0f10123aa8994ec63bc33470c23d7e43e`、native SHA `32561e600472b252a81f75b71cc140be246454c2929cb590a1d0127fd3c777f8`、source split `ad03a002ba84258b02301a431db295cb42e7dced2a568d4e6a755498679d3ab6` 均於啟動核對。唯一真程序在 `load_real('train',...)` 進 `source_gate()` 檢三 inner archive 的 member-name set 時拋 `ValueError: inner names`（source script 行175）。這發生在建立 `source-open` 監護或讀任何 XLSX member **之前**。實際空 train output directory，無 parent/state/gradient/raw/receipt。120s限額內 .12s exit 1；單CPU，程序 maxRSS 35,440 KiB。這不是超時計算、訓練未收斂、梯度不共同或預測方法失敗。唯一真訓練準備已消耗一次許可，不開任何正式 test/replay（亦不存在可授的父）。

| 分母 | 事前計畫 | 正式實際 |
|---|---:|---:|
| 允訓整run | 4 | **0/4** XLSX open/解碼 |
| 新真row、labels、投影 | 依合法真 N−2；名義4796 windows | **0** |
| 真 neural parent | 18 | **0/18** |
| 真 Adam update、sampled batch、共同梯度 | 名義135000／108 | **0/0/0** |
| 成熟 fit | 51 | **0/51** |
| 真 heldout run（主/重播） | 5＋5 | **0/5、0/5**（均禁） |
| 真各head MAE、各seed/組、detach／mismatch | 全23方法 | **UNVERIFIED，沒有分數** |

[前一來源資格](I1_DGLTPS_SOURCE_REVIEW.md) 既有僅合法兩low真檔的非退化與時序資格不被抹去；本次正式0新增 XLSX 解碼，不把之前source-only兩檔或整檔 SHA read 當本題訓練。原 DGLTPS metadata、外／全部內 ZIP及README和既定split hash均保持。兩個原先未開的medium train與五test仍完全未開／未解碼。

## 唯讀失敗定位（非重跑或讀取新資料）

由兩位獨立審查及本機停止後的 ZIP **中央目錄**純查核確認：exact split 九個 XLSX 真檔名、CRC、原與壓縮 bytes全吻合且無任何缺檔。每個真 inner ZIP 此外有一個自身頂層合法 directory entry：

| ZIP | 額外明示目錄 entry | is_dir / file size / compressed / CRC | 所列三個 XLSX |
|---|---|---|---|
| `1_Low_Flowrate.zip` | `1_Low_Flowrate/` | true / 0 / 0 / 0 | 全吻合 |
| `2_Medium_Flowrate.zip` | `2_Medium_Flowrate/` | true / 0 / 0 / 0 | 全吻合 |
| `3_High_Flowrate.zip` | `3_High_Flowrate/` | true / 0 / 0 / 0 | 全吻合 |

原先來源資格清冊的 nine-member表已按檔案語意列九份 XLSX，並未把明示目錄當資料成員。凍結 `safe_zip()` 返回**包含合法directory的所有entry名稱**；`source_gate()` 比對時卻直接取其結果與**純檔案**allowlist set相等。因此本次正確 fail closed，未擅讀任何意料外資料，但把合法無數據目錄項當錯誤成員。人工 fixture 僅寫入帶父目錄路徑的file，無明示directory entry；雖完整人工parser、fit／grad／時序及名義負載皆曾通過，卻不覆蓋既知來源包裝形式。這是**工程設計及兩道末審共同遺漏**，不是作者資料不相容、授權缺失或用戶問題。不能以事後容許目錄直接再跑該題。

## 監護、資源與回退

原 `/tmp` 正式唯一失敗目錄及 Git 忽略的私有副本逐 SHA 一致，不推raw、stderr、storage/actor或資料。4件7,243B（不含最終清冊），manifest SHA `57cf7c051cae2f273c29b2ba834af7f6c2dd8cec7f7b318a9ae5a5ff4f862f5c`：

| 原件 | Bytes | SHA-256 |
|---|---:|---|
| 唯一啟動 stderr（原 `inner names` traceback） | 1139 | `0a32d6ebfde640621fdc37481d250d076cfadaafe4b5f47be8d1c7db56264e6e` |
| 唯一啟動 stdout（空） | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| 唯一 time 原收據 | 1040 | `7506c7af22ea5356c63a5d8746eb44b02bc565e06af101824032f5ec6782e746` |
| 停止後中央目錄與官方檔案 SHA metadata 診斷（無row） | 5064 | `76db2e7bb64e5aa9ce9bd7f58f511354aadcdfd689545c27e1bc916259e24043` |

人工工程250件26,277,643B 原清冊 `f34e5c2296a410f5a91ddcdff2c25b1b51a670396698170b5d9e98180acaa26c` 亦保留，不能移作真父、真有效共享梯度或物理候補資料。已記名兩獨立責任：科學反方與技術裁決均唯讀確認相同「0 新真資料、0 train、合法dir preflight中止」；主控取共同結論，不同任務不可補一方分數。已同步原 S01 停止 SHA，任何未來新一般來源准入依賴需明訂：包裝目錄與資料檔語意分離、安全全entry、來源 metadata dry-run 於實驗凍結前、異根包含已知包裝形式及壞例。此必為獨立一般工程，不修改現S01、不授權重試S01，不得當共同參數科學正/負證據。
