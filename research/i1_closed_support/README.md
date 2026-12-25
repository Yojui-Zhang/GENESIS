# CS01 · native AxialInverse 閉合支持集的數值退化與物理矛盾

**預登／未執行。** 公開 main `eeea2c0a1103755e7bb2732b8b5300d64aaec6ee`，獨立 clean `dot/i1-closed-support-01`，原 `native/world/axial_inverse.hpp` SHA256 `f2227c13962fc5cc79130319fef02890296c6323f7c4b6124af83f349acc21e2`。先前審核額度中斷未寫入預登或執行；重連核 clean。AL-1.4 §10.2反向推論保持相容模型、失配及數值誤差分離，§9唯一權威不更動。本題是真原生純函式，不是I1票差、RC01 clipped latent、付費探測策略、版控或P1。禁止開庫、IPC、Studio、材料solver、舊資料／測集／訓練或正式升級。

## 真接點及非重複決策

`AxialInverse::observe` 以 `auto next=region` 裁上界 `load*u-v-hi<=0`、必要時下界 `lo-load*u+v<=0`，`clip` 使用 double 嚴格 `(da>0)!=(db>0)` 與 `db<=0`，空多邊形拋 `domain_error`，成功才 swap；`predictUm`/yieldMPa/hardeningGPa 讀支持集。`native/studio/load_lab.hpp:measure` 實以±10/50µm呼 `.observe`，三次載荷探測（pool含317/275/290），`redesign` 依其區間作功能預判，非外部實物證明。既有 `tests/test_axial_inverse.py`、`tests/world_loads.cpp:controls` 核正常兩帶、拒絕不污染、一次error0確定帶；WF3a的隨機讀數及留出比較不驗三個合法非零閉帶共縮至單點。本題判斷能否由 empty domain 推物理不相容，或須另區分數值不確定。不做多組掃描/重調margin。閉區間端點即合法，不可因零面積棄可辨點；本班人工區間非實驗室量測。

## 事前精確 oracle

原先驗 25≤u≤100、180≤Y=v/u≤310；u=1000/H_GPa。合成機制 r(L)=max(0,L*u−v) 微米。選 prior 內 (Y=242,H=30,u=100/3,v=24200/3)，故 r(317)=2500,r(275)=1100,r(290)=1600，均整數可精確以 double 表示。原pool允此三載荷（首317）；固定 `(317,2510±10)`, `(275,1110±10)`, `(290,1590±10)` 誤差皆合法端點，Y242/H30不同舊Studio固定Y250/H20，不是新資料。前兩帶要求 latent affine ≥2500、≥1100；290=(5/14)317+(9/14)275，故 290u−v≥(5×2500+9×1100)/14=1600。第三帶r≤1600，由左側正值知同latent，等號必同時成立，u=(2500−1100)/(317−275)=100/3，v=(275×100−3300)/3=24200/3。**唯一數學可行點**且與次序無關；其二進不可精確表示，不用候選輸出當真值。固定 r(235)=0,r(260)=600,r(275)=1100,r(290)=1600,r(317)=2500，Y242,H30。第三讀 1589±10 (hi1599<1600) 才是真不相容。

Positive representable control 同原Study名義 (Y=250,H=20,u=50,v=12500)，317/275/290真3350/1250/2000，固定 `(317,3360±10)`, `(275,1260±10)`, `(290,1990±10)`；同係數凸組合2000故數學唯一點 exact binary。r(235)=0,r(260)=500,r(275)=1250,r(290)=2000,r(317)=3350。非重跑舊策略或 actual simulator。

| 軌跡（全新 AxialInverse） | 先固定順序、error=10 | 精確期望 |
|---|---|---|
| F-A fractional order A | 317,2510→275,1110→290,1590 | 三接受，末 Y242,H30，5 load單值 |
| F-B fractional order B | 317,2510→290,1590→275,1110 | 同數學點，真支持與順序無關 |
| P representable | 317,3360→275,1260→290,1990 | 三接受，末 Y250,H20及5 load單值 |
| N genuine incompatible | 317,2510→275,1110→290,1589 | 前兩接受，第三domain_error，拒後七public bounds逐值相同 |

每步報 observe accept/refused(含異常)、前後 yield/hardening 與235/260/275/290/317共7個區間 endpoints；拒後逐值 exact equal。若某一步拒則該軌跡下游不跑，其他預登軌跡各自獨立完成，以全分母區分。兼容三組皆三accept，末每個 endpoint 距獨立oracle ≤1e−6（Y MPa、H GPa、r µm；只是數值診斷，不調正式門或原觀測誤差）；F-A/F-B分開保留點與寬度。N第三僅接受domain_error+範圍不變，且原 `auto next` 再swap證明正常拒後不寫原region；公開範圍非私有polygon位元比對。最多12 observe attempts、4初始狀態，非真獨立材料或學習樣本。違反即保留錯誤與受阻未跑，exit2，不能將錯拒稱真矛盾。只一次小組；若負例是數值失效，不改epsilon/precision/誤差界或資料；若pass也僅限此域，不一般化浮點界。真修正需另預登及主管裁，不自行接原solver/實物。

**資源**：只新 `research/i1_closed_support`，使用原純 `AxialInverse` header，C++17 `-O2 -Wall -Wextra -Werror` 單TU、只執行純邏輯，單CPU11（核98%+ idle）、總≤90s、tmp≤8MiB。無SQLite include/open、IPC、GUI、solver、權重、資料/真源、第二主機GPU。凍碼前推預登，後保原stdout/stderr/time/exit及未跑；最多3次只修工程錯，不能重跑已見有意義負例。回退 `eeea2c0`，正式main/solver不變。違反不升級，題後收束不增加其他浮點掃描。

## 結果 · `HOLD / ORDER-DEPENDENT NUMERIC REJECTION`（負例完整保留）

預登 `7c049efbcbd525a971e6104a6c44d3f4d8aa2792`、凍碼 `5ea235316bb440158cc556bcdbfb3ec574984232`；[cs01.cpp](cs01.cpp) SHA256 `8e16f5002a4fac7cabb6ae2caab383e402b4214237e609b3fcf984d58c48244a`，原header SHA仍 `f2227c13962fc5cc79130319fef02890296c6323f7c4b6124af83f349acc21e2`。唯一編譯 exit0、**實際 pure run exit2**（預登科學違反，非工程錯）；0.82s / peak RSS114980KiB / scratch37510B，CPU11，0次修正、無重跑。原 [stdout](receipt/stdout.tsv) `4c0c8a5e619a46ddeae3baaa77cf882af041eb32d7ac38e9e83d7a7d6b16fa62`、[receipt](receipt/receipt.txt) `b3beb52768e751a82f7574bffe232449f6fda47de79feba0fc98e75ac4869f31`、[time](receipt/time.txt) `656d19c803e4b6b5dc9e0abedd86ccfcd9adce5fa08a6c5596dc37d42d4a28bc`，compiler/stderr 都空，SHA `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。4初始狀態，12/12 observe attempts、10接受、2拒絕（1個數學相容誤拒、1個真矛盾正確拒）、0未跑、3/4 case gate。不是抽樣成功率，沒有另加同類浮點矩陣。

| 固定序列 | 實際結果 | 裁決 |
|---|---|---|
| F-A 317→275→290 | 前兩accept；第2後已算 `r290=[1600.0000000000018,1620]`；第三合法 `1590±10`（upper=1600）拋 `domain_error: inconsistent unloading measurements`。七個公開範圍與拒前完全相同 | **誤拒**：精確 rational proof已證唯一合法點，接納順序差不能解讀材料矛盾 |
| F-B 317→290→275 | 同三筆合法帶換序皆accept，末Y=[241.99999999999997,242.00000000000014]，H=[29.999999999999883,29.999999999999993]；最大端點偏差4.5474735088646412e−12 | 通過預登 endpoint-proximity 診斷，但非精確保守包含：H真30略高於high、r290=[1600.0000000000009,1600.0000000000018]略高於真1600；不得說嚴格包含已證 |
| P representable 317→275→290 | 三accept，末 Y/H 及五個r範圍最大端點偏差3.637978807091713e−12 | 通過有限浮點診斷，非普遍精確閉集保證 |
| N 317→275→290（第三1589±10） | 第三domain_error，七 public bounds拒前後exact相同 | 真矛盾（upper1599<精確lower1600）正確拒，不是把兩拒都當真矛盾 |

F-A與F-B的支持集合在數學上完全相同；目前同樣字節的合法觀測僅順序不同，結果一個拋錯一個可回傳相近點。不能把 F-A 留下的寬區間拿去與 F-B 當等同三觀測結果； ORDER endpoint delta=NA_incomplete。數值診斷 tol=1e−6 未改任何既有合約、不能用它替代嚴格不確定性包含。F-B末端誤差雖小，若將支持集拿來作功能臨界裁決，未證 outward enclosure。**兩類拒絕同一錯誤字串，但物理相容性不同。** `auto next` 再swap維持拒前原region，實測七 public bounds逐值相同，未測私有polygon位元。原 native `AxialInverse` 完全未改，無DB/solver/物理、GUI、IPC、舊測集或訓練。

重現（純原header單TU；預期exit2須保留，禁止為過門改epsilon）：

```bash
set -eu
dir=$(mktemp -d /tmp/genesis-cs01-XXXXXX)
export TMPDIR="$dir"
(ulimit -f 8192; /usr/bin/time -f 'wall_s=%e peak_rss_KiB=%M exit=%x' timeout 90 taskset -c 11 bash -c '
 g++ -std=c++17 -O2 -Wall -Wextra -Werror -Inative/world research/i1_closed_support/cs01.cpp -o "$TMPDIR/cs01" >"$TMPDIR/compiler.txt" 2>&1
 rc=$?; echo "compile_exit=$rc"; if test "$rc" -ne 0;then exit "$rc";fi
 "$TMPDIR/cs01" >"$TMPDIR/stdout.tsv" 2>"$TMPDIR/stderr.txt"
 rc=$?;echo "run_exit=$rc";exit "$rc"
') >"$dir/receipt.txt" 2>"$dir/time.txt"
```

**裁決／下一決策**：原 exact-closed-support 情形未過，不採將所有 `domain_error` 直接分類物理不相容的結論。對此已合法區間，數值不確定/物理矛盾需要分開出證：沒有 independent exact 機理式與證據時應明留 UNKNOWN，不自動丟合法觀測、不容許非法觀測。另案可評估針對當前確定有限閉半平面輸入的 exact rational feasible intersection 或可證 outward error bound；不得隨意加 epsilon 假造支持，且任何新實作用資源、合法數值域、維持真矛盾拒絕及精確機制須再預登。現階段只收負例和原範圍保留，保留已驗 WF3a 既有證據但不擴領域/狀態或提升誤差門。本組四根人工機制、三載荷/±10端點，不能推實物、全部所有幾何、機率或學習。雙獨立反審核有理數證明、凍碼及完整原結果；後續需主管裁 exact/bounded 方案，本班不自作修正、不再試更多順序/參數。原main及所有HOLD不動，回退 `eeea2c0`。
