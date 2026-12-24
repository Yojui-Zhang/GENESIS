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
