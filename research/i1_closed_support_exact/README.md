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
