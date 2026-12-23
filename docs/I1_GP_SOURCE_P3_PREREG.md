# GP P3｜官方 training-only 資料資格（紙上預登，非模型訓練）

**PAPER ONLY；尚無reader新碼、任何NPY與資料值真讀或模型訓練。** 受託 P1/P2 [真收據](I1_GP_SOURCE_P1P2_RECEIPT.md) 雙獨立 `ACCEPT_METADATA_ONLY`：官源外七entry、六原NPZ、30葉270中央欄位全合，P1只六opaque outer opens、P2零ZIP member open。這不表示NPY header已讀、實payload CRC已驗、作者名義shape、資料真時間順序或科學支撐已證。原GP来源、先封split/IDs/官方MD5/SHA與角色見[原紙案](I1_GP_SOURCE_PREREG.md)／[exact source manifest](I1_GP_SOURCE_MANIFEST.json) SHA `394f5f965c6076baa6ed273f8c37618968420ea121ce96e0b820e05c20696e06`，工具 `scripts/gp_source_admission.py` SHA `88fd71f7f32e79651c4861ddc25c9527c5bb5949f27c09f6cb17efb735e2b405`（`322cc71`，不可修改或另抄不同中央檢查）。本階段只問「指定訓練來源在預期資料格式、完整真序列及可觀察數值／激勵方面是否具有限之後續條件多步預測的資料資格，並報誠實限制」。**不選模型、不擬合或優化參數、不要任何MAE模型分數、不用source診斷調將來的實驗門**。P3實作、人工與唯一真source資格須雙獨立審查及主控分門授權；所有原 S01/SRC-G01/L07 等HOLD不動。

## 1. 真 source scope 與前置硬入口（先鎖身份／真讀窗口）

- 僅官方 FileID194545 `GPs_training.npz` 63,841,350B，MD5 `cbaaaa13646f4f57c74c0860be82c4a8`，SHA `431fd3f581b89b7487c2d01327385408e8287e7d2e2eb0780ba433cb4939fec5`，受保護原P1路徑；只讀不覆寫。整38名義rollouts全部同一次資格，沒有挑樣或切分。P1/P2已封root路徑及收據、P2 metadata receipt `fe0646ea7e0ef245778e8b0a80ee4bc1dadd9a658e832ae1060da398bf694717`，本次需核同原receipt／manifest／checker bytes及原training NPZ的真source pin。**`GPs_validation.npz` 以及 IID/transfer_1/2/3 四個test的原檔、NPY header或值一律不開／不讀或另hash**；其已有P2前後raw pins及中央metadata收據可靜態參照，不重開其實檔；source dir只核曾封名稱identity（不掃其他用戶資料）。
- 未來單一P3 trusted narrow reader 必須先 import 上一版 **同原 frozen `load_spec()` / `verify_flat()`** 對此 exact training 文件真核raw authority bytes/SHA+官方MD5、全部五leaf match中央metadata（此步ZipFile.open仍全阻，禁止NPY）；只有正常返回並封真preflight receipt，才能在**同一單一授權程式的受託監護**下允許一次讀training五個 exact name 順序如下。讀前/後真 source 全檔hash不變；任何異path、異root/未授葉、超額/重複開、先NPY後metadata、可見名義shape不符，直接停止，不重新讀、不能自動導向其他檔。`ZipFile.open` 真外監護記 phase、archive identity、attempt/returned、expected sequence；preflight中0，真資格5 exact opens，val/test及其他成員0。這是合法帶序的來源審核器，不是藉P2通過便可啟模型或任意整NPZ loader。

| 認列順序（官方training exact葉） | central bytes = compressed bytes（STORE） | 真CRC32需最後完整 bounded read核 |
|---|---:|---|
| `measured_velocities.npy` | 12768128 | 07eb7a0e |
| `constrained_torques.npy` | 12768128 | adf2f66b |
| `measured_torques.npy` | 12768128 | 41a278e8 |
| `measured_angles.npy` | 12768128 | 7e815567 |
| `desired_torques.npy` | 12768128 | 702f80a3 |

每葉讀上限13MiB，先核 header 才讀payload；central direct宣告合63,840,640B（不是已讀NPY），NPZ實63,841,350B含中央／local metadata；0新增來源。`np.load`／pickle或反序列化任意object均禁止，所有header未明schema立即拒。

## 2. P3數值格式與實member讀取硬門（不由中央size臆造header）

依作者 paper §IV：q angle rad、v angular velocity rad/s、torque Nm（作者物理單位，非自建感測精度驗證）；paper 1kHz、dt=.001s、14s/14,000樣本名義；README寫1Hz的敘述差異已保留。公開repo主幹 `3660a4bd7c6b011c8d02853bad3cce540708512c`（無實機DAQ logger），作者 [data_extractor.py](https://raw.githubusercontent.com/rr-learning/transferable_dynamics_dataset/master/DL/utils/data_extractor.py) SHA `0826e8e09a374dc55ecf388d23fcaceacfd1857171c9aaca90a3a224e033d07d` 預設discard_prefix=1000，不能套進本研究改分母；data_loading.py SHA `47da624802af3eb3e42877f72c07b990146269c9a2f373aa54b7df49cffa5a5b` 用 constrained+measured torques 等資訊不同，evaluation.py SHA `1ee6dff637be03edaf27faf87e8369ff21e1c4f5747b6a2708fd8ee9f5477db2` 只說array索引而非DAQ順序。作者主要benchmark Sine/閉環角度非本GP事前目標；不借其分數。沒有實encoder/DAQ精度或時序獨立驗證；binary64儲存不能充當真物理精度。作者pre-sampled GP `desired`意圖有時整段在執行前生成，此是**作者protocol證據，不是實時DAQ驗證**；實constrained/measured即使相同index也不當作未來已知命令，絕不作未來model feature。

硬格式唯一允許：每葉解碼shape **(38, 14000, 3)**（episode/時間/三joint），NPY float64 scalar，明確 descriptor `<f8` 或 `>f8`、C-order (`fortran_order is False`)，不得`=f8`/`|f8`/float32/object/struct/complex或其他型別。不轉shape或dtype救資料；header ≤4096 bytes、每葉exact原bytes及無尾extra。中央每葉12,768,128B與 `38×14000×3×8 + 128` 相容，故在header前置/≤4KiB界下其實排除13k或float32作等長變體（這是metadata算術，不是已解shape）；實header若不符HOLD別裁 prefix 或改14k/13k shape。禁止將train的1000步隨作者CLI先丟，38×14000×3=1,596,000真預期標量/葉，五葉7,980,000，每38×14000=532,000真預期時間點不裁任何原行；每episode而非每相鄰step為資料來源組，不能冒充532,000獨立root。

具體安全順序（將來獲准才實作）：

1. `ZipFile.open` 僅允training的預註冊五member；由同一stream順序提取 `\x93NUMPY` 6B、明示version `(1,0)/(2,0)/(3,0)`（不猜其他版）；version1長度2B LE，v2/3長度4B LE；>4096或長度0/不滿即拒，header逐有界read。ASCII可判合法字元和NPY格式，v1/v2按規格latin1/v3 UTF8嚴格decode後僅含合法三鍵文字，結尾newline、padding不引入詞；不要把header任意執行。以 AST 限 `Dict`且僅三個string key `descr`, `fortran_order`, `shape` 唯一、無重複或額外鍵，逐value只允安全literal scalar str、bool、exact3 int tuple（bool不能當int），不接受呼叫或其他表達式。先驗明確dtype、C order、shape與合法 magic/version，禁止pickle。
2. 以合法shape維度乘法（在分配前設整數上限）算 payload bytes=12,768,000，必 header prefix+header length+payload=12,768,128 exact中央值且≤13MiB；不得依其他shape算後截。完整 bounded read，最多MIB chunk、payload+1限與真EOF；前各prefix/header/payload統一流式CRC32驗等 pinned每葉 CRC、標明實read bytes、CRC/EOF和raw header exact bytes/hash（private ≤4KiB）。真ZIP reader完整CRC與獨立CRC算術均核；若中途報CRC／short/excess、source hash改、非合法header即停。所有已取資料若未達資格留小原因/收據，原source保持，無重試。
3. 只有正確header後讀合法payload、用已確定dtype/byteorder的`numpy.frombuffer` 解出shape，不用`numpy.load`/pickle，保留實order和真數值，若需要統計使用自然數值，不將儲存精度當感測精度。每葉全1,596,000 (`isfinite`全真)、所有38episode保留；不補Missing、剪尾、clip、轉換來源或lag最佳化。任非finite incl Inf/NaN直接資料HOLD，留失敗定位的episode/index/channel計數不export原row。
4. 完全重複rollout硬拒：以各episode五葉數值各自 canonical little-endian binary64 C-order（+0/−0視同0，已保finite），依固定五葉順序流式hash聯結一整episode，若hash相等再數值逐項確認**所有五葉整段全相等**則資料身分支撐HOLD，不抽掉任何episode。另統計 `desired_torques` 完整plan exact等價類（同一 canonical array hash且逐項確認）、其他每葉各自的完整episode重複類與其數，不能把重複意圖作獨立訓練激勵根；不以單純某一葉相同當全episode重複，也不把合法flat持續或相鄰相同值/重複時間索引當dup。全38名義rollout identity hash保私護，公開只aggregate與必要independent-count；共同desired plan非自動造新或挑去重，真科學配對方式需P3後另裁。

## 3. 只 source diagnostics（全38、三joint；禁止模型或用後果挑lag）

僅若五葉全部過shape/CRC/finite/identity硬門，在原完整training 38次記錄進以下**預註冊診斷**。各值真標來源固定；報每段/每joint與全38合計，不把異常剔除、不據數值選網路或調門。聚合均為所指定原SI量綱；浮點 RMS、MAE、mean、max/min、nearest-rank p95 `sort(|x|)[ceil(.95*n)−1]` 等描述不代表真硬體精度、因果法則或參數已學得。前置結果不能授真test、不能展臂或生成model父。所有派生diff/乘除/RMS/mean/SVD/統計以finite檢查、溢位／invalid或非finite即fail closed（唯一預定INF零分母以status與JSON null表示，不以NaN/Infinity序列化），無clip/重尺度救overflow。

### (a) 量級與輸入支撐

對 q/v/desired/constrained/measured 全五葉，逐episode/每joint原14,000個真值，另Consecutive increment (14,000−1)個真差（`x[k+1]−x[k]`）、合計及每組min/max/mean、量級RMS、相鄰差 RMS/abs p95/max，真分母；不以大小放寬法則或填值。特別列全38不同episode與exact desired-plan數／重複情況。每joint desired pooled `max-min>0`（嚴格真變化）與每episode各自零變化數；不把pool nonzero等於每根獨立激勵。

固定 desired pooled matrix `X` shape (532000,3)（episode內原序縱接，只中心化各欄 pooled mean，**不**作按joint幅度、環境或結果標準化；units Nm同量綱），計三singular values `s0≥s1≥s2≥0`（SVD `compute_uv=False` 或數值等價，明示算法）。秩 tol=`eps(binary64)*max(N,3)*s0`，要求 `rank==3`且`s2/s0≥1e−3`、每joint真range>0。`s0=0`則ratio0/rank0，明示不合格。此為可辨輸入支撐的硬source資格：任何失敗如實HOLD此候補的後續三路意圖證據，不稱資料偽假／不能永遠學習、更非因果可辨識或跨物理。每段短時相關、同GP plan或依約束介入仍存在。SVD為診斷，不是預測器fit。

### (b) 約束與實際扭矩差

在同記錄index上分別 `desired−constrained`、`measured−constrained`，逐episode/joint及pooled各14,000或532,000分母，真abs mean/RMS/p95/max及signed bias、exact `!=0`計數和固定 `abs(diff)>1e−3 Nm` 計數／比例。比較只是 observed discrepancy／可能 safety override與真回報落差，不把每一次非零差宣稱確知哪個控制事件引起；不能以constrained/measured未來值餵 predictor。作者描述不給每一筆命令責任或 DAQ因果順序；P3不做真干預或控制。保留全部truth diff，無固定劇本或重採樣。

### (c) 不調lag的10ms運動學描述及耦合選擇停門

按作者名義 dt=.001s（不當驗過的時鐘精度），每episode固定使用不重疊10步完整區間 `k∈{0,10,...,13980}` 共1399 blocks、最後一區間到13990。episode尾13991..13999共9點沒有足10步block，不丟raw且仍計(a)/(b)及NPY全分母；不跨episode拼接或根據誤差改phase/lag。每joint真記錄 `Δq=q[k+10]−q[k]` 對 `Iv=.001*(0.5*v[k]+Σ_{i=1..9}v[k+i]+0.5*v[k+10])`（梯形近似，不是已證感測同tick）與 residual `res=Δq−Iv`。逐run/joint與pool每joint 38×1399=53,162對、合三joint159,486對；每run/joint 1399、不當每block獨立root。報RMS(Δq)、RMS(Iv)、RMS及MAE(abs res)、abs error p95/max、bias、真 nonzero Δq count、ratio `RMS(res)/RMS(Δq)`，固定本 DT/lag，無從多shift挑較佳。

明確零分母：Δq RMS=0且res RMS>0標 `INF`並算超門（JSON不可NaN/Infinity，ratio null+status）；兩者0標 `ZERO_MOTION`且ratio0無支持性，pooled某joint若該情況亦不接耦合候選（無動量測證）。其餘照實有限ratio。**若 pooled 任一joint ratio>.25、或114個run-joint中的 ratio>.5超過10%（至少12個，含INF），或者pooled零運動無支持性，原梯形 q/v 耦合的候選前置不通過。** 這不宣布資料錯、不能直接排除獨立直接forecast；P3完成後主控以兩審另裁是否可提出不同直接法、不得事後調lag/修改閾值救 coupling。不碰source物理模型、不擅自用其他encoder精度重解。若通過也只是支持該10ms描述性橋、非證DAQtick/真物理定律。

## 4. 資源、固定人工例型與故障前置（後續另授權）

人工先於真NPY；固定不相交人工fixture，使用小型syntheticshape（2×32×3等由test的獨立受託人工expectation指定，**production CLI只認38×14000×3真source配方**，同header validator用其受控人工constant）。不含任何GP資料、先明示complete IDs，不從case名字截string推分母。如下3允+18拒，獨立fixture construction/真正故障層先全部驗，不試跑checker、錯即停，不修／補第二次。若需人工破損Zip CRC，必先從唯一根EOCD及中央entry exact filename驗offset／寫指定欄位及前後差驗，禁止搜尋PK magic；用可直接表達的合法／不合法NPY header/payload純人工bytes，測試不執行header內容。人工工程同真checker/監護，不使用原未收件SRC-G01工具。

| IDs | 固定人工條件、預期 |
|---|---|
| P01/P02/P03（3允） | P01 exact合法 little-endian f64 C-order NPY header+payload；P02 exact合法 big-endian f64 C-order（不同byte order同可解值／CRC）；P03五小葉二episode完整窗口，故意已知不同intent/response、固定手算10ms積分/torque差及rank/duplicates描述，完整監護只允五次。來源資格為工程fixture非真科學結果。 |
| N01–N05 | magic錯、unsupported version、header length>4096、非literal/call header（不執行）、header duplicate key（未能覆蓋），各格式拒。 |
| N06–N10 | object dtype、float32、native `=f8`未明endianness、錯shape、non-C-order (`fortran_order=True`)，各拒；真C-order bool型別必exact。 |
| N11–N13 | N11合法header但實payload短、N12合法header但實尾extra：人工ZIP中央member及root pins皆如實依當事bytes封，真正到**header+payload exact length accounting**門拒；不是宣稱已看到ZIP reader實體尾或short EOF。N13真CRC read不符（由獨立人工唯一EOCD根中央精確entry修改CRC，人工root bytes/SHA/MD5及中央期望同改、header／size原樣；不提前因錯root manifest拒而冒稱測過CRC）。 |
| N14–N15 | 完整合法格式但一數非finite（source HOLD）、兩完全相同五葉整episode（duplicate identity HOLD），不能刪其一繼續。 |
| N16–N18 | 錯 training source SHA（metadata先拒，0 NPY open）、未授validation/別member scope（真open前拒）、完全合法shape但pooled desired rank/變化條件失敗（支撐HOLD，非資料不真）。 |

另P03 primary五葉全部真讀，附三個純memory解析子控（不額外ZIP開檔）：M1 完整相同desired plan而response不同的兩真artificial rollout辨別（identity distinct=2、plan distinct=1，非全dup）；M2固定10ms q/v一致手算及零運動ratio狀態；M3固定10ms q/v不一致ratio門不過而資料finite仍合法。其分母獨立列3/3解析子控；N14附一個finite極大值導致派生RMS溢位的純memory子控須fail closed（另1/1，不新增ZIP或真資料），不能當21主cases之外的真資料。所有21 case均按預定具名期望、actual source open/CRC/fault對照；任何人工建構不成立，不進完整矩陣；任一完整工程case未過即停，不為後來真NPY放寬shape。在真正人工前（不讀資料）先驗現有同Python/NumPy是否import可用、版本/hash、thread=1環境及AS/單CPU（不安裝新的依賴；實源程式是否可用須此門），不當P3試產物或科學證據。人工一CPU≤30s、256MiB AS、fixture≤2MiB、小證據≤8MiB、各檔≤1MiB，原件留存。

若雙審與主控批准真資格，另**唯一**官方training P3程式一CPU≤120s、384MiB AS、每leaf bounded≤13MiB、五leaf原合63,840,640B（含headers只讀入記憶／逐流，**不另extract/duplicatedisk原payload**）；小診斷/原header/receipt/monitor私證≤8MiB、每檔≤1MiB，source原raw保留，逐leaf read count/true CRC/實bytes/endianness/version/header sizes/shape、statistics完整分母/cap/time/RSS/member log hash及源前後sha。固定5已准member讀實payload一次，後續in-memory只作上述診斷，不再解NPY或擬合。任安全/源/形狀/資料身份/非有限/資源/激勵硬門不合保失敗原件和停止位置，不追加訓練、補樣、再篩或改parser重跑。梯形耦合描述門與資料source資格分判，如需純直接預測另由主控和雙審裁定。原真payload、NPY原行、全部私人軌跡與任何計畫模型不上Git，公表aggregate與引用、來源及記名雙審。

**當前停止：只有P3紙案，0新reader／0source access／0NPY／0science。** P3工程及真正train-only資格均需要另授權，validation與四heldout仍不開，後續研究尚未預登。原S01/G01等HOLD、I2/AL及正式First Mind/Genesis門不動。
