# K01 source / implementation freeze before build（未授編譯、人工或正式）

接續[紙預登](I2_K01_FINGERONE_PREREG.md) `3a862af`／澄清 `5885ae0`。這是最小工具凍結供雙獨立碼審；現在只已經依法取得4個固定公開text原件及靜態實作，**0 build、0任何run、0正式8F6D6O、0GP/World/mesh讀**。未使用xacro/客端宏執行、ROS、mesh、任何archive、動力solver或硬體。原本停止點皆不動，main保留。後續須兩審與主控先另准小build+不相交人工，結果與binary另freeze後再獨立審和主控批准主評；本文件不自授。

| 未編譯、未執的凍檔 | SHA-256 |
|---|---|
| `scripts/k01_fingerone_study.py` | `139526cd91f6179379d5e3a94e67cb08b71e2b2a21b29f609ea658b0624ff1f9` |
| `tests/k01_fingerone_kinematics.cpp` | `d3780601ecef18d716ed3c37eca739bf7990e77631287960d1e80284a9e63734` |
| `tests/test_k01_fingerone_kinematics.py` | `a148d6e8c008fde00770c03e99472570ad6316d8cd0d3c92b44132ba3ce7bd94` |

## source custody & finite explicit binding

唯一四個公開 raw text取得各 exact原byte/SHA，`taskset -c 1`/`timeout30s`/256MiB AS/64KiB源檔cap，實1.24s time maxRSS13,868KiB exit0，4/4原件 13,683B（含BSD-3 LICENSE）；原件連來源URL腳本、stdout/err/time保存專案gitignored `runs/public-research-sources/fingerone-k01-a1dfd635/`，0700/0600，8件16,202B（不含末清冊）；私清冊 SHA `37a612103e44dafc6b72d931572a47b28014ff00d79867e5cac88e0ebe034bec`。原commit a1dfd635及四file完整source pins、License/credit均見前紙案和明示[研究source binding](I2_K01_FINGERONE_SOURCE.json) SHA `28766e73f7e32bd5ea250506188218b21ea754ebb02297be2aa3a725e18a1b89`（不推raw、不將作者未核物品質列真值）。該小JSON僅逐顯式原joint/offset/axis/父子/角界與0RPY手工不變轉譯，固定source identity、original line refs、所有未知物性，未執行或另做xacro通用解析器。實 authorise 先核原四個shorttext pin、整binding SHA、同原kernel 3 SHA；`native/runtime/rigid.hpp` 不改。沒有open任何mesh/GP或實機。License原文件保留，不為作者背書。

[正式20 case封表](I2_K01_FINGERONE_CASES.json) SHA `0e61e20f5146f377597f1331555f2a5c3097f26643ec5eb48517a9e7e0f26d30`：只8F×6frame、6D（D01/02/03真正外層源pin/顯式unit=deg/axis錯，D04/05/06單個角越名義界真送原native）及6O；F02/F05 q0=π/2 exact same binding f64 limit bit pattern，不clip。非finite/未授identity先拒。D02只能拒明示錯tag、非由數值普遍推錯誤單位。每個正式case先固定唯一ID與真正target fault layer的獨立簡核；未全部成立不啟任何formal native/policy。拒絕硬門是故障層與無合法post-pose，不以native錯誤字串拼寫代替，本scope不回填任何舊case規則。

微C++ `tests/k01_fingerone_kinematics.cpp` 直接 include原 `rigid.hpp` 的 `Rigid::times`與`hinge`; 固定三轉動框架，local `T(origin).times(hinge(pivot0))`, 固定tip translation，不造solver，沒有輸入mesh/path、沒有World commit。所有關節成功才輸出6 frames，否則無合法stdout pose。`scripts/k01_fingerone_study.py` 在可信outer source binding/units/source chain exact JSON precheck（不將source角超限gate提前轉外層），獨立explicit 4×4 `R_y R_x R_x` / T比較全部frame的m/rotation/orthogonality/det和segment長度；保存實stdout/stderr/request/子PID，不鏡像原Rodrigues、不跑assembly/contact。正向F05非交換差為原紙證負對照，無額外native case。

理想精確packet用 `a+b*sqrt(3)` 的規範有理整數比 `[a_num,a_den,b_num,b_den]`，正den / gcd1。P* exact z `17/50−4/25 sqrt3`，elbow exact z `17/50−2/25 sqrt3`、y=±2/25。O01/O02完整UTF8 JSON packet完全同（只有合法tip及UNKNOWN elbow），O03/O04合法elbow另給；source-caseID/隱q/branch metadata**不進worker argv、stdin或private state**；6次獨立子程序 `--policy` 只收 stdin bytes、無原source或frames讀；信任研究binary，非惡意同UID sandbox。custodian先對真nominal native F07/F08 frames核與精確符號近似坐標一致≤1e−10而不洩tiny roundoff；精確domain源證書由紙上代數給，不將任意近似/量化點當完整inverse。候選策略只認已證point完整兩支和其exact elbow的資訊足夠時過濾；已證P_out無解；其餘包括source可達rest域外UNKNOWN，不建通用IK。完整觀測包保存及同資訊解析必等價、非學到方法或真sensor。正式監護預計11次native（8F+3角界拒）、3外guard拒0native、6 policy＝17子PID；全部canonical report與原實input/output先seal，主+唯一重播相同，PID/time分帳。

## 固定人工異根建例計畫（未執行，待雙碼審及root build授權）

`tests/test_k01_fingerone_kinematics.py` 明示獨立人工名字 art-root/...、base (.13,−.04,.21)m、各不對稱nonzero origin、首axis Z（不同名義ODRI Y）、後兩 .04/−.02/... offsets、tip非原.16、全部limit±1.6rad；**不讀official source或正式F/D/O case JSON，不用正式P*、兩名義pose或source q**。恰8個人工case IDs，一批真child前獨立constructor逐項確認合法位元、故障位置、無正式source/case；未符即停、不藉重跑修fixture。目標是同micro-native骨架及外層安全故障層、policy scope工程，不是正式三關節數據點。合理的拒因文字差異不替代故障層；保真拒原因及是否native實調。

| ID | 受控artificial內容（建例前固定） | 唯一預期 |
|---|---|---|
| A01 | 異根全部q0，nonzero local origins, Z/-X/Y軸 | 原native真1次；6frames hand positions及R=I對照 |
| A02 | 同人工鏈，僅首Z活躍π/2 | 原native真1次；不對稱local offsets手算，位置與Z旋轉、非原名義點 |
| A03 | 同人工binding/tag/chain，唯q0=2rad>1.6 | 真送native1次、拒且空合法stdout，來源guard不得搶先拒 |
| A04 | 人工正例唯source pin錯 | 外guard拒、0native |
| A05 | 人工正例唯unit=deg錯tag | 外guard拒、0native |
| A06 | 人工正例唯人工第二axis −X→+X | 外guard拒、0native |
| A07 | 合法canonical理想packet不在本證書域（人工tip=(.1,.2,.3)，elbow UNKNOWN，不是任何正式O） | 真policy 1，UNKNOWN非無解 |
| A08 | 同A07但加入不合法hidden_branch欄 | 真policy1，輸入拒且無合法stdout，不接hidden ID |

人工預期3 native＋2 policy真子程序=5、3 guard拒無native，8/8。每人工case的input/output/guard/custody/score原件保存，源/data0、正式rows0；完整fixture前置有 `construction.json`，手算位置與旋轉直接常數（A01/A02）不由native答案倒推。人工不調模型、source、正式門。人工若任何未符合即HOLD原件；不正式跑。實編譯若另准只用現有g++17/jsoncpp、不改kernel/網路或安裝；小build單CPU30s/256MiB AS，人工單CPU30s/256MiB AS、單檔≤1MiB/每輪8MiB，真命令限獲授後才定binary SHA及原編譯receipt，不能將這張未執計畫當已成功。
