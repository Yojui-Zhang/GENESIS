# CSE01 · 有界整數量尺的精確閉支持集候選

**預登／未執行。** 直接父支已公開 CS01 `ee941360f1a97df91afa68452be13b30194cc236`（原 main `eeea2c0` 祖先），獨立 clean `dot/i1-closed-support-exact-01`。CS01 原native負例 run2、完整12次/3-of-4結果及[原始回條](https://github.com/Yojui-Zhang/GENESIS/blob/ee941360f1a97df91afa68452be13b30194cc236/research/i1_closed_support/README.md)保留不改、不重跑。F-A合法閉帶被double誤拒，F-B換序成功但非嚴格包絡。只針對此決策缺口的隔離小證書／候選；不改正式 `AxialInverse`、solver、runner、門檻、AL/G5/P1或main；不以epsilon/long double當精確證明，不開庫/IPC/Studio/舊測集、真資料、作用或訓練。

## 明確有限適用域及真caller限制

原 `native/studio/load_lab.hpp` pool={200,225,240,250,260,275,290,305,317} 整數MPa，noise 的 nominal error±10/50 µm、每個策略3次。但 `sample(load,60)+uniform_real_distribution` **reading一般非整數binary64**，實際沒有「已量化整數 µm」來源證明；`axial_design::stressMPa` 也可非整。因此本候選不是直接兼容或正式修復，僅供外部另有可信量尺/閉帶/身份證據的一次最多3筆支持集。原先驗 `25≤u≤100, 180u≤v≤310u`、原殘留模型 `r(L)=max(0,Lu−v)`；前述 pool exact integer，e∈{10,50} **必須已驗精確整數 reading∈[-50,13750]**（prior r最大13700 加最高誤差50）。API 接 double，先 finite、整數與域的檢查再 conversion，不接受外部任意隱式取整，不將原真噪聲四捨五入。這些 runtime checks 不是證明真量尺／權限。非整／域外／未證量尺／已達3 accepted 或非支援操作＝`NumericUnknown`（不誤判物理矛盾、不改 state）；3 accepted 是本候選資料容量，**非付款/重試額度**，拒/Unknown 都不退款/授權，外部每次嘗試另計。對本域 type/range 合法且 upper=reading+e<0，由非負殘留則是真不相容。hi≥0 保上界 Lu−v≤hi；lo=reading−e>0 才加下界 −Lu+v≤−lo。hi=0合法閉帶，不能視為 missing。

## 小算法與精確界

常駐 `std::array<Line,10>`（4 prior半平面、每accepted≤2，共≤10），最多3筆，trial copy先加 constraints後精確可行性成功才採納，拒／Unknown保原。bounded compact prior 的非空閉多面體（含線段/單點）至少有一個兩條線性獨立 active constraints 的極點；枚舉其所有非平行線對≤45、每個檢全部≤10個不等式，不用面積、不clip successive roundoff、不新增依賴/無界歷史/通用solver。Cramer 令線 (a u+b v≤c)，交點 (u=U/D,v=V/D)，D=a1*b2−a2*b1、U=c1*b2−c2*b1、V=a1*c2−a2*c1，若D<0整體變號；D=0跳過。exact feasibility `aU+bV≤cD`。bounds：|a|≤317、|b|≤1、|c|≤13800（任何 conversion 之前已核域），|D|≤634、|U|≤27600、|V|≤8,749,200；|aU+bV|≤17,498,400、|cD|≤8,749,200。u≥25故所有 feasible U>0。u/v extrema直接rational，r(L)對整數1..317由 affine min/max再max(0,·)（monotone）；Y=V/U的凸組合是以各點正u為權重之ratio，故 extrema在vertices，H=1000D/U同理或u單調。|r numerator|≤17,498,400；與den≤634交乘≤11,093,985,600；Y cross≤8,749,200×27600=241,477,920,000，H cross≤634000×27600=17,498,400,000；其他U/V比值量更小，均遠低int64。無arbitrary輸入fraction compare，std::gcd規範分子分母且D>0，精確輸出 n/d 不轉double冒充 outward；fractional / 域外 query 明確Unknown，不偷偷cast。若有限精確判別無可行vertex才 `ConfirmedIncompatible`，前提是本域及真閉機制成立（非證材料實驗）。原 `redesign`、真sensor、連續讀值以及>3讀仍未驗/不支援；只回可靠小域句法數值證據，不新增部署路徑。

## 預先鎖定測件與 oracle

只**新exact候選**跑，不執行原 native。固定CS01的F-A/F-B/P/N原讀數（見父支 exact rational proof），另兩個獨立正控GQ/e50：GQ01公開 `afea27bff3f3901d558063c63297754de50f0371` 已固定單次 `(317,3425±10)` 後 r200=0..68700/137；r317=3415..3435（因 u_min=3435/137 at Y180，r200=w−117u）。只引用其**一筆非退化精確範圍**，不重跑其舊策略/205 load（205不在原Studio pool）。e50用同 fractional真值，317/275/290讀2550/1150/1550誤差±50，仍原 proof 邊界同時緊。F-A/B、P、N等原exact點/矛盾語意不變。

| family | 先固定操作 | exact期望 |
|---|---|---|
| F-A/F-B | 317,2510→275,1110→290,1590（B換後兩次序），e=10 | 6/6 accepts；末u=100/3,v=24200/3,Y242,H30，r235/260/275/290/317=0/600/1100/1600/2500，各雙端exact n/d，兩序同點 |
| P | 317,3360→275,1260→290,1990，e=10 | 3 accept，u50,v12500,Y250,H20，r=0/500/1250/2000/3350 |
| N | 317,2510→275,1110→290,1589，e=10 | 前兩accept，真矛盾第三ConfirmedIncompatible，原acceptedCount與9固定區間 endpoints逐值不變 |
| GQ | 317,3425±10 | accept，r200 0..68700/137、r317 3415..3435，非退化 |
| E50 | 317,2550→275,1150→290,1550，e=50 | 3 accept，與F同exact點（同兩lower/一upper） |
| gate controls | F-A已3 accepted再傳合法第四筆(250,267,10)；fresh分數reading317,2510.5,10；fresh域外reading317,13751,10；fresh合法y=-50,e10 hi<0 | 前三NumericUnknown、最後ConfirmedIncompatible，原 acceptedCount/固定9區間 endpoints不變；另同一fresh fractional query200.5明拒Optional Unknown（非observe） |

20次預登observe total（F 6/P3/N3/GQ1/E50 3=16，再4gate）；預期15 accepted（F6+P3+N2+GQ1+E50 3）、2 incompatible、3numericUnknown；4gate及query拒不得恢復外部額度。4初始原對照＋新GQ/e50為6主序列、gate fresh按固定，非獨立真實材料統計。每步報status/accepted count/固定區間（u,v,Y,H,5個r），拒前後exact rational比較同一canonical n/d；GQ額外r200/317兩範圍。末兩序同一exact真點。原state不可變由 trial-copy/固定存儲及公開值核證，非指已測機器的raw位元/持久性。若任一不符合，保留負結果 exit2、未跑，停止；不得改誤差、加更多cases、重跑舊native或一般數值掃描。

**資源**：父支原負例只讀引用。新research純header及單TU、C++17 `-O2 -Wall -Wextra -Werror`，1CPU11（再核idle），總compile/run≤90s，scratch≤8MiB；報 sizeof 固定state/lines、logic cost（不是bench節能）、raw stdout/stderr/time/exit，無外部依賴、DB/IPC/GUI/physics/權重/實物/GPU/第二工作站。僅研究支，預登及凍碼推核，唯一正式純試件；最多3次只修工程錯且留原，科學負例不重跑。回退 `ee94136`（失敗證據不丟），原求解器/實際世界不更動，正式HOLD維持。

## CSE01 結果 · 有界 exact certificate，實際連續量尺仍 HOLD

預登 `c53dded5e19087e372146270f7e3ddf2ccde5866`、凍碼 `e8620f2f155a7eb3a6337c83dfc461c8ab479eef`；[exact_support.hpp](exact_support.hpp) SHA256 `7f82158882946cf53dd149f3d4689e7a0741dd37a41c6a2410d236f1a95ed06c`，[cse01.cpp](cse01.cpp) `0c3e1c7b71759d811a7e26a01c8e7e0fcc00d05c9071fe7190dcf3939eb11da2`。唯一編譯0／純run0，0修正，CPU11，總0.84s（含編譯）、peak RSS110488KiB（含編譯）、scratch47066B。固定常駐候選 state `sizeof=248 B`（10 Line×24B + 兩計數32-bit），每個 vertex enumeration ≤45非平行pairs×10次線檢；臨時 `next`/foreach/extrema、stack與程序工作區不含於248B，未測部署的 latency/能耗或內存等價。原[stdout](receipt/stdout.tsv) SHA256 `69b08c695df61206b4d0f4a365e64f4b5d1ad182b923bed9c78408a266c99f4a`，[compile/run receipt](receipt/receipt.txt) `43ca65ffd33e1cd543fa486b8e075d0157fa2409ccd1dd4bf49886501f220b4d`，[time](receipt/time.txt) `a30f4a2345f4510bd1398d9ecbfc8435d8af3ca3e60e5752fb1e30f80b2d3b45`；compiler/stderr空SHA `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。0原AxialInverse re-run、0真資料／物理solver／DB／IPC／訓練／世界改動；CS01 run2保留。

| 實際固定組 | exact結果（每端canonical numerator/denominator，不輸出rounded double） |
|---|---|
| F-A/F-B | 6/6 accepted，F-A第二步 `r290=[1600/1,1620/1]`，第三合法帶接納；兩序最終同唯一點 `u=100/3,v=24200/3,Y=242/1,H=30/1`，五 r=0/600/1100/1600/2500；每個端點逐值exact相同。對照此前CS01 F-A double錯拒及F-B非嚴格包絡，原結果未重跑。 |
| P | 3/3 accepted，u50,v12500,Y250,H20，每個 r 同precise oracle |
| N | 前2 accepted，第三 `ConfirmedIncompatible`（upper1599<exact lower1600），9公開範圍+acceptedCount unchanged |
| GQ（一筆317±10） | accepted；`r200=0/1:68700/137`、`r317=3415/1:3435/1` exact，非退化positive，並非重跑GQ策略 |
| E50 | 3/3 accepted，±50合法閉帶同fractional exact point |
| fourth、fractional、out_of_domain | 3 `NumericUnknown`，完全不轉成已付合法觀測或矛盾；前述9 public endpoint及accepted count逐值保持 |
| negative_hi | 合法型別域內但上界−40<0，`ConfirmedIncompatible`，保持之前支持集 |
| fractional query | `predictUm(200.5)` 明拒 (`nullopt`)、不改state |

**全分母 20 attempts，15 accepted／2 ConfirmedIncompatible／3 NumericUnknown，無跳過，另1次fractional query拒。** 6主初始支持家族+3 fresh domain gates（fourth重用F-A且不新增讀），非統計樣本／真個體。完整輸出逐次 before/after9區間，拒後公開範圍及計數exact相同，trial local copy在候選 feasible才commit；未量copy bytes之外的私有位元或持久記憶。至少此數值合同、小域精確閉界都符合先驗oracle與正負例，不以浮點容差偷擴觀測 band。兩反方獨立覆核線性可行域、Cramer/int64輸入界／極點完整、exact arithmetic及原始row分母；不是形式驗證全部可達程式、未測部署或任意量尺。

**範圍澄清**：本 exact API 只有輸入數字，沒有provenance/ACL參數；它能拒**接收到的**fractional/域外值，但不能認證某整數真有物理整數量尺，不能偵測外部已偷偷轉整數/偽造讀數。預登「未證量尺→NumericUnknown」是未來真正可信主管必須在本函式前拒絕/未知的外部前提，不是現有函式自行檢測身份。原Studio uniform_real 會產生一般非整µm、既有 `redesign` 線性壓力也常非整；沒有量尺/權限新證據**不准接此候選到既有caller**，更不准取整、自認可靠、或將 `NumericUnknown` 當材料矛盾。三筆 accepted 是小型支持資料容量，不是實際購買/讀取上限；外部每嘗試仍要計入付費（不因不相容或域外退回），本候選不持有/重發任何活授權。

重現（新候選純邏輯唯一，禁止重跑父支／舊native／正式Runtime）：

```bash
set -eu
dir=$(mktemp -d /tmp/genesis-cse01-XXXXXX)
export TMPDIR="$dir"
(ulimit -f 8192; /usr/bin/time -f 'wall_s=%e peak_rss_KiB=%M exit=%x' timeout 90 taskset -c 11 bash -c '
 g++ -std=c++17 -O2 -Wall -Wextra -Werror research/i1_closed_support_exact/cse01.cpp -o "$TMPDIR/cse01" >"$TMPDIR/compiler.txt" 2>&1
 rc=$?;echo "compile_exit=$rc";if test "$rc" -ne 0;then exit "$rc";fi
 "$TMPDIR/cse01" >"$TMPDIR/stdout.tsv" 2>"$TMPDIR/stderr.txt"
 rc=$?;echo "run_exit=$rc";exit "$rc"
') >"$dir/receipt.txt" 2>"$dir/time.txt"
```

**裁決**：`ACCEPT_CONDITIONAL_EXACT_INTEGER_CERTIFICATE / HOLD_REAL_VALUED_INTEGRATION`。在明定有限整数輸入及已知真機制/閉帶下，精確halfplane證書避免CS01數值誤拒，保真矛盾與 unsupported分離；未驗真source、一般實數、>3讀取、其他機制、物理和正式自主。不得同版替換現有 `AxialInverse` 或真solver，亦不能透過取整或稍增epsilon變成一般解。未取得合法明定量尺與接入前，原native的已知closed-boundary失效仍HOLD；只有主控另案可裁連續實數及實際證據接入。回退 `ee94136`，保留父支負例/原main；此有限題已充分，不新增同構精確掃描、通用solver或長歷史框架。
