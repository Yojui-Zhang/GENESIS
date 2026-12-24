# LC01 · 四站、十二購次內的有界32B收件／實付記憶

**預登記，有限表示工程，待主控裁決。** 基準已公開 [LB01](../i1_local_recheck_budget/README.md) `7936392ac2827c25581441e47bbd2c7c60262173`（待審依賴；若否決則本下游停止），正式 main `37b04104a304abda0ef4ebd98a24772c01695122`。只有本研究新目錄。LB01視實付與到件為兩種時計，但原 [LocalRecheck](../../native/world/local_recheck.hpp) 核心32B+1B計數=33B，不能在 [M04](../../docs/I1_M04.md) 原32B限制宣稱可接入。[M02](../../docs/I1_M02.md) 是固定每鍵 uint8＋int8 的有界累積、壓縮與反轉測試；M04 固定29B base＋3B四場票差和收件計數，未使用本和數限制下的列舉編碼。此題只裁決**可否在保留原凍base及原margin/UNKNOWN/latest精確語義時，容納合法已付購次**。不重做M02/M04或LB01策略矩陣、不改 Runtime、治理、HOLD、正式驗收、封存或 J2/P0。

## 事前固定最小表示

四有號 margin 每次合法支援 `support=base.predict(x)*(positive?1:-1)`∈{−1,0,1}。原更新 `v += support` 或 `latest: v=support`，任一步最多增加絕對值總和1（可能下降）；真缺測不更新。故從零開始，任一固定12購次內的合法狀態有 `sum(abs(v)) <= used <= paid <= 12`。原有號5bit在此域也不溢位。這只是充分的**表示域**，不是聲稱每個狀態對每個凍base都可真達。原base 不可另外存舊歷史、共用外部記憶或重算已遺忘資料。

- magnitude 向量 (a0,a1,a2,a3)∈非負整數且總和≤12，按字典序映射 rank0..1819。數量C(16,4)=1820。以剩餘和R下候選首值的suffix計數 C(R−candidate+k,k)（k=剩餘維數）整數加總求rank/unrank，不建額外查表。bit0..10放rank（11），11..14四符號（0不得帶負號），15..18存used（4），19..22存paid（4），23固定0；恰3明示uint8 bytes（不用signed移位、bit-fields或隱藏表）。合法值讀回絕對值、負號、used/paid精確相等。encode拒絕 margin超±12、sum>used、used>paid、paid>12及非法範圍；decode拒非法rank≥1820、保留位非零、負零與計數／總和不合。失敗不默默清空或當合法零；只測 codec，並非已存在可信持久格式或世界writer。
- 以獨立四層非負迴圈按字典序列出 magnitude 向量1820種，逐個排序序號與rank相符/unrank回原向量；每組枚舉16個sign mask，負零者必拒decode；所有 canonical signed 向量共16641。對每個canonical signed向量的每組sum≤used≤paid≤12，以完整域逐組roundtrip，總數139139（獨立組合數 `Σ_z N_z(13−z)(14−z)/2`）。這是位元表示與不變量檢查，不是獨立根或學習樣本。另測228個未用rank、保留位、非法sum/counter、encode out-of-domain（含極端整數），不掃全部2²⁴種碼。合法例的encode(decode)須逐byte相同；異常按類型、預先指定全分母報。
- 候選只持有本人的原 `AttributeMemory<true>` 29B + 3bytes，不加外表、身份表、記憶歷史或常駐 pending。固定域同步每次buy(site)前核site/cap，確認合成費已花即先將paid+1，**才**讀取回調的合法標記或明確空；有標才原公式更新margin與used，缺失保留原信念。用一個已付而回報非法 x=128 的合成診斷，仍保留實耗paid且拒寫margin/used；錯site或超cap是買前拒，無讀callback、無新費。此不是實際權限、未知成交、退款、真身份、異步或重複收件契約；人工操作者保證每buy已合法支付且最後只回一次結果。只讀既有固定輪詢site=paid mod4；不重寫active tie／暖機、不繞過原used語義。預測、reverse的latest和原界式分別保留，不能改閾值省記憶。

## 固定原生對照與硬門

- 原樣 `LocalRecheck` + uint8 paid（33 B）作同資訊參考。在共同已凍結合法 bit0 訓練（x0..95，96筆；全128域核對），沿用LB01四真符號+−++，完整與站0確定缺尺兩條固定 paid-clock 12購次，各臂實際按自己 paid mod4 選站；同每次結果、費及順序。逐購比較四場margin、used、paid、reverse及全4×128 prediction（原accum與latest解讀各一次），所有已付、合法到件、缺件、四終判全分母分列。完整12/12收，缺尺12付9收3缺，逐步一致。第13買拒且未調閱讀callback；不再比較LB01的舊到件時計D或策略收益。
- 表示極值只在站0重複合法正支持12次及站1合法負支持12次（兩新最小控制各一）；兩者逐步跟原native相符且達±12不溢位，每條只供符號/界驗證。另一組短流程同已知bit0凍base，站2先兩筆累積+（margin2），再 latest負支持（覆蓋成−1），付費缺尺（不得清票），latest正支持（覆蓋+1）；保持全部原reverse/predict語義。全球未知base的另一路，以96次同一x0標記產生原gated UNKNOWN，合法標記各一次累加及latest，中間缺讀一次；三付二收，used2，所有margin=0、預測UNKNOWN。不能把無讀當合法零貢獻，也不靠空結果假verify。因現有凍base的 gate 為全域固定，這不聲稱同一base先-known再-unknown可達。
- Scope控制另用獨立初值：錯scene4先拒(0 paid/used、0 callback)；合法site的一次付費已認定但收到x=128，付1/0學且信念不改；下一次在既定12cap內合法新買方能更新（非免費重試舊票）。逐步原生參考相符。固定counter上限不代表任意長時不溢位。
- 硬門：所有rank/unrank與canonical組數精確、非法碼拒且不正規化；原base保持、每個實際合法更新和觀測語義逐值等價、缺尺不學、錯scope及超額前拒、已付非法回報分帳；`sizeof(Compact)==32`實測與static_assert同，原參考應33。任何不符保留原值停止，不重開舊矩陣。這個表示雖然不降固定個體payload容量門，仍不能自動升M04採用門、不得宣稱等運算/能耗或新學習。分開報常駐bytes、解碼的邏輯暫變與程序資源，沒有大型表。單CPU6空閒時，編譯＋唯一執行≤90秒、暫存8MiB；輸出與資源實耗留收據。無訓練重複、獨立根、正式模型、真實世界或個體資料；本題達標後若無真合法付費來源、實際可接權威caller與成本證據，即停止擴建。

## LC01 結案 · 固定十二購次域內保留32B，不變更 M04 策略裁決

預登 `7fe8183`，凍碼 `735291d5ff55c209ce70b056ec4a73584f148e2c`，[逐步原生收據](LC01_NATIVE.txt)。唯一正式編譯／運行 exit0，全部固定硬門符合。原兩個header保留 bit-exact；只發布研究源碼、完整收據及本記錄。

**位元表示驗收（不是學習樣本）**：1820/1820個magnitudes之獨立字典序rank、unrank一致；16,641/16,641帶號向量全部 canonical。每個符合sum(abs(v))≤used≤paid≤12之組合共139,139個，三bytes與獨立預期碼、roundtrip完全相同。獨立閉式：對k個非零margin，C(4,k)選位置、2^k選符號，從每個正量減1，餘和連同 used、paid、未使用額三個非負差額總和12−k；總 `Σ_{k=0..4} C(4,k)2^k C(14,k+2)=139139`。這是可合法**表示**的域，不是假定凍結模型所有狀態均可達。12,479組負零sign mask（1820×16−16641）、228未用rank、固定 raw malformed五組（保留位、used>paid、paid超12、兩計數均超12、sum>used）和固定encode非法五組（含INT_MIN、超幅、sum與counter）均逐組拒。未掃全2²⁴，未聲稱任一位元翻轉都可檢出：另一個合法碼仍可能不是原已提交事實。此格式沒有身份認證、完整性或保存權限。

|原生相同資料對照（每臂）|已付、合法標記、缺讀|終局／關鍵證據|
|---|---|---|
|完整固定paid-clock|12、12、0|margin=3/−3/3/3；終判4對0錯0未知|
|站0缺尺 fixed paid-clock|12、9、3|margin=0/−3/3/3；終判同4/0/0；站0原信念未由缺讀支持|
|同場累加正、負極端（兩各別控制）|各12、12、0|各嚴格達+12、−12，無溢位|
|latest覆蓋控制|5、4、1|同場+2→−1→缺讀仍−1→+1|
|frozen base為全域UNKNOWN|3、2、1|合法0支援仍有2筆原生used，margin全0；缺尺不是有標0|
|scope：已付收到非法x|1、0、0（另1筆非法）|拒學保paid1；未把非法標成缺尺或成功|
|scope：隨後另一次真正合法購讀|1、1、0|本根 paid2、used1，只是新買，非免費重送|

正常結算57/57步的 used/paid/4個margin及 `reverse` 與4×128×2解讀模式的 `predict` 跟原樣LocalRecheck+paid逐值相等。其分母為每臂52合法標記、5真缺讀；另同scope已付非法一次，每臂共58個已承認合成購次。兩臂只是相同資訊的工程對照，不能算116筆獨立根。四個12筆情境中第13次買前皆拒（兩臂×4 = 8），另錯scene4 兩臂都在read前拒、零新費。它們不是已付嘗試，不混入58。scope非法x經確已付之同步回報，paid保持1/used0；沒有將不合法回報送入margin更新或退款。這只對本次明知付款結果、同步且不可重入、單次回調的假設成立，**沒有**驗非同步、外部資料真實性、收件身份、競爭、權限、重送、實際交易或崩潰。

**容量口徑。** `sizeof(Base)=29`、三個明示uint8 payload bytes、持有唯一底層base的 `sizeof(Compact)=32`；實際原生Reference（原32B+1-byte paid）33B，固定常駐認知表示節省1B，沒有查表、外讀歷史或共享可寫記憶。解碼的語意State24 B、Magnitude16 B、Reading8 B 是各邏輯暫體大小，非同時實際棧峰；多次rank/unrank整數suffix求和之成本確會增加，待真使用才依資源與效用比較，不能從尺寸或本機整段時間推等運算、等功耗。此題只恢復固定32B表示門的可行性，不宣稱滿足其他容量、正式 I1 或 M04 策略門，也不證十五次以上購讀、不同站數、不同更新幅度、真新父版本或持久格式可用。

重現（從研究分支根目錄，空閒單核6）：

```sh
out=$(mktemp -d); export out TMPDIR="$out"
(ulimit -f 1024; timeout 90 taskset -c 6 bash -c '
set -eu
g++ -pipe -std=c++17 -O2 -Wall -Wextra -Werror -Inative/world research/i1_local_recheck_compact/lc01.cpp -o "$out/check"
"$out/check"
') > "$out/native.txt"
diff -u research/i1_local_recheck_compact/LC01_NATIVE.txt "$out/native.txt"
sha256sum "$out/native.txt"
```

唯一執行 wall .85s（user .81，sys .03），GNU time峰值RSS83,112KiB（含編譯與鑑別試件，不是候選獨自部署成本或實際多程序合計峰）。結束暫存目錄41,409B（執行檔37,264、time49、目錄metadata），非實測高水；`-pipe`、全新TMPDIR、shell檔案上限。逐步結果4,258B，SHA-256 `2c8112bdea511f896cafd8a75354a026375c936f44dc2a12fd999ec52786fb08`；原 LocalRecheck SHA-256 `5b5be8b2dbb80bb95677b1deef8fd5c5b5ed08cba05149fd736eeb38c5e8e414`、AttributeMemory `3ab25c01dd7a6783bfd133f855aceb1752a3d8744250fe4c1b8ffd342a690104`。保留舊 LB01 33B 責任分離、M04失敗與所有原門不變。到此收束固定域codec，沒有實際可核權威caller或真費用收益前不擴充持久資料表、快取、通用壓縮或查證策略。
