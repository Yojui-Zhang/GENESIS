# I1 新 GP 真機械觀測候補｜獨立來源資格紙案（未解任何 NPY）

**PAPER ONLY，尚未放行本機傳輸、reader實作、真metadata確認、NPY讀取或科學實驗。** 這是另一個原生機器人機械來源的資料准入，不是S01共享雙壓試件更名、也不是SRC-G01修補。原 [S01](I1_S01_CLOSE.md) 在正式真TRAIN之前即停止、0訓0父0持出；原 [SRC-G01](SOURCE_METADATA_GUARD_CLOSE.md) 停損於人工N25b、完整工程門HOLD。兩獨立後審據原人工 bytes 已確認：錯patch實落內層CRC byte offsets 298..301，真正root中央目錄始於367、root中child中央記錄始於421；不是新測試，不是證明已通用修好，亦**不得重開、修改或重用未完成的G01 checker**。所有過往HOLD保留。

## 1. 科學缺口與本階段限界

L07只是真閉環同設備兩步觀測預測，S01未產生真參數共享結果。此新來源的價值在另一種真物理系統的長跨度記錄：若作者協議確證完整GP生成的**意圖 torque 序列**在該段執行前已知，可獨立設計「給定整段合法意圖及已實際取得的過去／初始觀測，封存真正多步 measured response 後果預測」的可否證問題。這不同於把同一期輸入命令視為因果干預，也不把對整段已知意圖的條件預測描述成在線預知未來的實際控制、實測扭矩／角度、碰撞或監測 feedback。可能有 supervisor/limit/safety/實際 actuator feedback，故非孤立開環植物、非反事實真因果律／主動控制、非通用新物理。尤其 `constrained_torques` 可能受真狀態及當時約束修改，不能把它的未來值拿來偽造整段事前可見的意圖。作者若不能證明已知 intention 範圍、時間對齊、單位與合法 prefix，只能收資料限制或HOLD，不能設規救分。

本階段只問受託取得的六個官方GP NPZ原件是否能在**未讀任一NPY**的狹義平面容器契約下取得 metadata-only 准入，非證可學性、科學目標或 transfer 性能。資料資格後還需另預登科學比較（整來源/trajectory split、legitimate history、未見作用意圖、新工況、同資訊強基準、多步誤差／最差群、號稱控制需額外真正干預）。不從 source header 或公開作者評分預先挑模型，也不以本資料替換既有I2個體、G4/GSC、First Mind或First Genesis。GPLibrary傳輸尚未放行本機；無權打開任何實 source、NPZ/NPY，無新工具、模型、訓練／推理。

## 2. 官方來源、版本、用途及封存的 transport

MPI作者研究資料：[DOI 10.17617/3.ZT6K7P](https://doi.org/10.17617/3.ZT6K7P)，公開CC0；採原作者 [paper](https://is.mpg.de/uploads/publication_attachment/attachment/589/ICRA20_1157_FI.pdf) 及 [transferable_dynamics_dataset 官方程式/README](https://github.com/rr-learning/transferable_dynamics_dataset) 的資料文件命名、分割。以來源署名及DOI保留，外部程式只作來源説明／對照，不安裝或執行。主控已在正常官方公開下載入口獨立取得 exact selected six GP files，實 bytes hash/官方MD5已逐件核；這六個獨立檔是 NPZ，外ZIP只是一次官方download transport，不把外包裝當第七個獨立物理run。

主控已核公共raw transport `Edmond_GP_selected6_official.zip` 大小92,230,575B、SHA-256 `871bb864ace3782ed3e590f38770b5ba20a79fd4cb9e5d892384f7fbf5c56ad0`；合法 Library 跨環境檔案目前**只在已取得／封存之雲端與Library側，尚未materialize此研究主機**。不在Git保存raw或另找來源。Library搬運核離線hash；原件識別由主控保管，無本機私史一起移送。主控再獨立核已封雲端原包的真中央目錄（0 NPY open）後，將預期整包及6roots manifest明文固定於 [I1_GP_SOURCE_MANIFEST.json](I1_GP_SOURCE_MANIFEST.json)，SHA `394f5f965c6076baa6ed273f8c37618968420ea121ce96e0b820e05c20696e06`。外 transport 平面 exact 六個上述NPZ名稱＋`MANIFEST.TXT`（388B、壓縮118B、CRC e732c331），後者僅中央目錄確認，**禁止打開**。外各7 entry method8、flags2056、system0、external_attr0，名稱及各size/compressed/CRC由該JSON逐筆硬pin；不接受任意dir/extra或其他包裝，不臨時調allowlist或轉抓資料。

固定整 source 身份與用途／官方原file ID：以下完整SHA為主控以官源實得文件逐件核的值，不是從本機未讀資料偽造；官方MD5輔助一致性，SHA-256亦硬pin。順序固定如下；source split 訓練／驗證／持出從作者命名先定，不以內容改組。

| 官方 NPZ basename（File ID） | exact bytes | 官方 MD5 | 主控已核SHA-256 | 名義用途／整段數 |
|---|---:|---|---|---|
| GPs_training.npz (194545) | 63841350 | `cbaaaa13646f4f57c74c0860be82c4a8` | `431fd3f581b89b7487c2d01327385408e8287e7d2e2eb0780ba433cb4939fec5` | training / 38 |
| GPs_validation.npz (194544) | 5041350 | `a823cc5dd2dec54debe30e006225ec7c` | `b3c32a95b7e11b0aad9074a1a3f5fca74a5471e3b6cce25572782938631528db` | validation / 3 |
| GPs_test_iid.npz (194551) | 15121350 | `b6e276717c17b3ded833cb182ef918d1` | `6f71ef897e1d24e18ef9c033bbb9452382b08e2f1cff5b6cc20a1834e27af81b` | heldout IID / 9 |
| GPs_test_transfer_1.npz (194557) | 15121350 | `240ec2eae23b9fb1a45a3c2a84ad924a` | `9b1de7a69f6dbb4792441415c3d69755ec80535a392fd64fce556cc7270f286a` | heldout transfer_1 / 9 |
| GPs_test_transfer_2.npz (194542) | 15121350 | `d9aa845a7f03f2843a65a7279d39364d` | `726efa43d2965f9334f410a096b064de746cff9c840bfa5239fbbfcff16bcc32` | heldout transfer_2 / 9 |
| GPs_test_transfer_3.npz (194558) | 15121350 | `11a7a1e6555f5ed1d63b4335e7ac9163` | `2b03e0f2326d389c2c96d99c38b8e9e553df5c13fd7468430f87b1023e3470c6` | heldout transfer_3 / 9 |
| 合計 | 129368100 | 六個 | 六個 | 38 / 3 / 4×9 名義 |

以上段數與 split 目前依作者名義紀錄，**NPY 真 dtype/shape、實 trajectory count/時序/有效行數 0核**。作者 paper記1 kHz、README另有1 Hz筆誤（但 dt=.001、14s/14,000樣本之名義說明）；這是待核資料描述差異，不把倍率或 torque命令與量測同tick順序猜為真。未持出任何結果。leaf bytes與 `38×14000×3×8+128` 等尺寸相容，**只是一個metadata算術相容性，不證shape/dtype/header**。作者公開 [`DL/utils/data_extractor.py`](https://raw.githubusercontent.com/rr-learning/transferable_dynamics_dataset/master/DL/utils/data_extractor.py) 的預設 `discard_prefix=1000` 是其benchmark處理設定，不當本研究先驗刪除規則；實release究竟是14,000或13,000等須另授權train header/資料資格後確認，若不符新預登shape/time門則HOLD另裁，不默套或改prefix/分母。原作者 `data_loading.py` 使用 constrained＋measured torque 資訊，其分數與僅合法desired plan的本候補資訊不同，不可直接借用；作者 evaluation.py 的 `u[k:k+p]`、obs k→k+p indexing 亦不證明DAQ內順序。只在合法預抽desired-intent索引上作條件後果預測，不把資料下一個index稱已施力/真同tick因果。未來資料資格只採training/validation合法指定部分先開（另行雙審與主控授權）；四 test全身份一直凍持出，不為了判 shape/範圍提前開其中NPY、不透測試header或資料列給訓練器。原 public dataset 已公布，不冒稱從未被人研究的秘密blind。若實數量與作者說明不符，完整紀錄、依另預登合法全真記錄門判或停，不人工刪段重分割。

## 3. 本次窄域平面容器契約（非通用checker第二版）

主控已在雲端原件**僅中央目錄**看到現有六個平面NPZ各 exactly五個ZIP_STORED regular leaves，basename固定，無directory/nest。該階段沒有開一個NPY header/payload。以下真bytes為已核的中央目錄條件，compressed bytes與原bytes相同：

| 六個root中每份的五個exact leaf filename（固定集合） | training每個bytes | validation每個bytes | 4 test各root每個bytes |
|---|---:|---:|---:|
| `measured_velocities.npy` | 12768128 | 1008128 | 3024128 |
| `constrained_torques.npy` | 12768128 | 1008128 | 3024128 |
| `measured_torques.npy` | 12768128 | 1008128 | 3024128 |
| `measured_angles.npy` | 12768128 | 1008128 | 3024128 |
| `desired_torques.npy` | 12768128 | 1008128 | 3024128 |

主控獨立重核雲端exact原件的中央目錄，依上表固定leaf順序各root CRC為：

| root | velocities | constrained | measured torques | measured angles | desired torques |
|---|---|---|---|---|---|
| training | 07eb7a0e | adf2f66b | 41a278e8 | 7e815567 | 702f80a3 |
| validation | 9d28fec5 | 2da326fe | 9481175c | b6a7ac38 | fe3ed22b |
| iid | e0413c02 | f5611bb3 | edab049a | 5f504bd1 | f3eb9a3b |
| transfer_1 | 6f368fda | 44b6d854 | 9437786f | 0accdc1b | 767aa9a5 |
| transfer_2 | c8fc5d9b | a353285c | d7caa67d | cfd29520 | 0aa4481e |
| transfer_3 | eff86f69 | b0666f69 | 963453a4 | bf5cebdc | 0ae49dd6 |

每個內部真entry method=0 STORE、system=3、external_attr hex01800000（permission-only POSIX 0600，type0在本具名flat格式明定regular、無dir/symlink）、flags=0、rawname=name、comp=size。全部在 [固定來源manifest](I1_GP_SOURCE_MANIFEST.json) SHA `394f5f965c6076baa6ed273f8c37618968420ea121ce96e0b820e05c20696e06` 先封，JSON原bytes hash及 duplicate keys拒，**不允以未來candidate同次讀取自報期望值**。本地reader與另一獨立審核只讀預定schema/metadata，exact source MD5/SHA/bytes+逐leaf中央目錄&format六欄相符才收；不由CRC、檔案bytes推NPY型狀或label。

此來源事實允選用窄域專屬現有 stdlib `zipfile`／hashlib：**不是使用未收件SRC-G01或改S01 reader，不另開通用巢狀工程**。只處理已確認這六官方個別平面 NPZ（及事前人工fixture）；不自動推廣到任意zip、容許任何dir或支持任意深度。讀前及未來真正授權的逐member解碼都用同一凍版reader/同一manifest與相同exact checker（不是兩份相異set guard）。

- 外 transport 只作受託搬運：先核外ZIP exact bytes/hash及主控獨立固定目錄manifest；全entry path／type／duplicate／alias／CRC元資料；只允那六個明示傳輸NPZ會員，另`MANIFEST.TXT`必須中央目錄存在且精確但never open，按階段批准 stream `.open()` 六個外ZIP member bytes 至專屬新受限目錄，以已授官方exact相對名寫檔，never `extractall`、不取任意nested data；逐root bounded length+1／EOF、outer CRC及真MD5/SHA/bytes完整對應，缺件／多件或metadata不符整phase停止，保原件。外7項其他metadata與格式逐一 exact，`MANIFEST.TXT`沒有打開、沒有目錄，不可在執行遇錯後新允項。wrapper開 root NPZ 檔位元只是驗 transport，不等於任何 inner NPY 解碼。
- 平面 NPZ checker：在每個實file只讀該file raw bytes做SHA/MD5元資料（包含壓縮member仍是 raw，不解析NPY）；`ZipFile.infolist()`只取中央目錄，每 root exact5 `regular`，**全部禁止 directory entries（即使0B）、child/nesting、額外regular／缺少、絕對或有`/`或`\\`/drive、dot/traversal/device alias、Unicode/NUL截斷、大小寫alias、重名、symlink/special/矛盾DOS/POSIX flags、加密、非STORE、任何raw path非固定5個ascii名稱**。每 entry原/壓縮尺寸exact正值、CRC exact匹配獨立manifest；根量 cap先驗；期望manifest 6檔30leaf唯一、source pin映射完備及JSON原bytes SHA。所有true root metadata 6/6吻合，raw source before/after SHA原樣；`ZipFile.open` instrumentation監護平面NPZ **NPY open calls=0**，正負皆0；任何scan失敗保拒原件，不讀任何member救錯，不宣稱完整讀取CRC（central CRC值只是metadata；真payload CRC另需bounded read）。不自動放寬類型或路徑以接受其他NPZ。
- 後續合法資格階段在根source及metadata checker完整、兩獨立終審+主控另授權後，才以同一個凍版reader先再核 root／manifest/central，逐指定train/validation member bounded read：限預登 header bytes／合法NPY magic version、shape正與dtype非object且無pickle／非惡意／消乘法溢出、exact expected payload+header byte count、真read EOF/CRC／source SHA；先判單元／actual segmentation/time relation／可見意圖範圍才作有限資料診斷。未來明確授權什麼member及資料行、數值/分組/飽和/品質標準，另具source-only子協議；本次不提供 NPZ loader讀 NPY 實作。不得以`np.load(allow_pickle=True)`、讓archive執行任何內容，不能把header解析成功當真值/時序。由於 root official 原leaf均約固定大小，若stage later需真正資料讀取，逐leaf bounded stream/array 不用把所有來源資料同時載RAM，保留來源完整而非人工裁切。

## 4. 階段及雙審啟動門（每份只在當時明示允許的封版）

| 依序 | 允許工作／真資料範圍 | 硬停止、交付 |
|---|---|---|
| P0（本紙面） | 讀已有公開來源metadata／原收據、預封身份用途與授權；**0本機materialize、0真檔讀、0模型/reader code** | 紙面提交、兩獨立審查及主控下一批允許。 |
| P1（另准 transport＋獨立 expected manifest） | 主控先只用其已封雲端原件中央目錄封六個flat NPZ exact leaf CRC/size/type、outer mapping、root official pins及原bytes hash，**0 NPY open**（此獨立雲端metadata現已明定JSON、尚未在本地開source）；僅該公用原ZIP透Library合法傳入本機gitignored源區，stream六root archive原bytes，0 inner member讀；過程保 transport 往返 source hashes。 | 不讀任何 inner NPY；若 Library／hash/CRC/命名/size/資源不符直接HOLD，不換data、不重新下載。交通包裝不是model input。真source metadata preflight另 gate。 |
| P2（另准實作/人工、小真metadata） | 狹義flat reader 資格用不相交小NPZ artificial，5固定合法regular名字；完整工況包含多/少、extra zero-dir、duplicate/casefold/alias、symlink/DOS、加密/非STORE、wrongCRC/byte、archive pin/manifest重複、cap等。所有 artificial test `NPY open count=0`，正確明拒／exact scope，先顯式列全部case id及完整分母，不以截字串或猜family計；fixture獨立簡查真正故障層及期望差，在任何整矩陣前若人工fixture不成立，停止，不能誤啟整輪。用stdlib writestr造可直接表達的拒例；若有真synthetic central flag patch只能先獨立定位EOCD唯一有效根中央目錄及核當前entry確切名、對固定offset寫入，前後差驗，禁止搜尋`PK` magic。人工fixture construction與其故障差證明只在呼叫checker**以前**，不得作暗中先跑checker或試調；完整人工矩陣一旦開始任一不符即停止留原件、不再修補/重跑。固定一套工程才可凍reader。P1運輸可獨立先完成，但不開NPY也不算本機真source preflight；**P2人工須先於本機真NPZ中央目錄准入**。經雙審及主控再許可，**同checker**對真六 NPZ逐root中央目錄及 raw pins metadata-only dry-run，先於任何NPY；無科學行數申報，實核6 roots/30 metadata leaves、0NPY/0rows。 | 人工範圍不合或真metadata不合皆停止、不就真root例外調reader或manifest。真metadata合格收receipt、checker+source+manifest hashes與資源，獨立 double-check raw admission；尚0NPY decode。 |
| P3（另准 source qualification） | 精確指定 training/validation 若干真member做bounded header/dtype/shape/payload CRC與source診斷（由主控逐門明示）；保持IID/transfer四root不開，真序列分割及命令可用時間要核。 | 源資格/缺失/時序/作者差異照實，不選模型或看test；僅另行可反駁科學紙預登，不能自動訓練。 |
| 未授後續 | 新的有限多步意圖→實觀測後果預測，合法資料和同資訊強比較另定；完整GP意圖是否在一開始可用是必要前置；若將來選.1/.5s同封多步outcome，短horizon只允該短窗合法已知意圖，不偷較遠已執行命令；強物理kinematic/action-conditioned ARX/直接端點預測另議，本資料階段不預登候選模型。不以真正執行後才知的constrained/measured torque序列或未來角度當意圖；只在heldout合法後果對照，不能由描述性dataset造因果干預或主動控制。 | 科學 prereg、雙審、凍模型、獨立父門及test許可是另外階段。未過停損、無改名復活。 |

## 5. 預算與資料保管（此紙面尚0實支出）

P1 outer transport精確92,230,575B、cap100MiB，六個root合129,368,100B、每root≤64MiB，outer+6root=221,598,675B（不含搬運暫存）。受限串流傳輸與6root hash/outer CRC單CPU，120s程式cap（Library transfer自然等待分開，不暗中重下載）、256MiB AS；原＋唯一路徑materialization＋必要外ZIP搬運暫存若同時存在，disk新工作檔保守≤384MiB（外ZIP兩份＋根合約313.83MB＋小收據仍在限內），真實總和／time/RSS明列。source按root各file實際原bytes，不用一般先前1MiB證據封卷規格去切改官方完整raw；metadata/診斷/報告原每檔≤1MiB，私證≤8MiB。暫存／原件若超限直接HOLD、不刪原件救預算；確認真source保存於專屬gitignored目錄，原雲端與Library仍保持。

P2 artificial fixtures小型≤2MiB總、source-specific metadata逐leaf平面契約；真六root只 central+raw SHA/MD5 streaming，六個root各5條、N sizes exact（每leaf cap13MiB、每root declared direct uncompressed total≤64MiB），單CPU、人工/真 metadata各獨立≤30s/60s、256MiB AS；不read NPY，非完整解壓/逐row驗。所有真原件及前置receipt分開累積記費，不借以前剩額；主控持有source hash的獨立查核複本，兩審可在metadata-onlyscope核而不開data。P3 尚無預算授權，若日後只合法指定 header/單member逐流驗提議每單程序≤384MiB AS並另定時間/cap；不把六根未壓縮NPY合算成已執行讀量或科學訓練份數。真file/庫／raw trajectory、Library ID與完整資料不上Git，僅source metadata、DOI/credit、切分、aggregate收據及版本可公開至研究branch。

**當前唯一文件承諾：此時0本機官方GP source bytes materialized，0 NPY opened，0 reader/new code，0實驗。** 兩獨立審查及主控必須明確另允許下一階段；任何後續HOLD保留原收據，不改 SRC-G01/S01 或補過去科學分數。
