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
