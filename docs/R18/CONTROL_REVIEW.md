# R18-G2-P 主控回條｜R12 負 Y、29 號保形定位

**裁決：LIMITED（只能定位責任層，不是唯一根因或修復）。** 在同一個 1.26 格銷請求下，A/C 先有共同未擴孔粗場和銷衝突。兩者擴孔至同一有效軸後，各自採取的外壁支撐流程不同，**最晚到保存粗場時就有可核對的幾何差異**。不能由此判定哪一柱令體積首次超過 5%，也不能將已合格的原 A 被選回記為 C 的新生成成功。[事前唯一紙面包](https://github.com/Yojui-Zhang/GENESIS/blob/194ce553a4e216ea63ef5a8e486c2c659f9c962a/docs/R18/G2_ENTRY.md)。

## 同件、版本和量尺

檢查的是[歷史原提交](https://github.com/Yojui-Zhang/GENESIS/commit/146632de598423704d8fa1663f0d3ef40849ec25)與[凍結表原列](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/docs/results_reuse/r12_selective.json#L3861-L4045)；前一個[預登記](https://github.com/Yojui-Zhang/GENESIS/blob/d030440624b66d8b13cc9ef17d81b6c70f19d775/docs/R12_SELECTIVE_PROTOCOL.md)保留。原三個目錄的報告、最終粗場、mesh、量規由既有檔案讀回核對，總表與 Git blob `cc889c2e27ff8af65e80d02e403d5c7ee6a85d2b` 逐位元一致。未執行舊二進位或模型。數位模擬尺度不等於實物校準。

| 證據 | 固定識別與限制 |
|---|---|
| 輸入 | seed 29，南向中心 [−.1,−.98]、原軸 [1.2,3]；銷 1.26、間隙 .09、壁厚 .75、位移上限 1 格。三臂同一有效軸 [1.3528966555898545,3]、同 pitch .08695652173913043、同量規 `ca78aab0d502be97f367d8843a6b0ba7f74a212c2dfe3a1c4b490e957a389368`。不是將三份 request 說成逐位元相同：A 無 half_depth；B 有 half_depth=1，C 另加 measure_first=true。[支撐請求](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/scripts/study_support.py#L21-L31)、[選擇性請求](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/scripts/study_selective.py#L15-L37) |
| 產生器 | 原二進位 `c44f2dbba5ef6c940cf6e2eeeb7b712f9907a9e337647fc5b80943c7e524a0f0`，manifest `95e447c35157f88ab1ca59f4ff46805253a35ccc14a35e9bc8d0add18ad7b800`，seed 29 的 prior `d20a3a1bba4b46913edd4738ed517d8335a18f29afc2c37f0ea491bbd7e7f7d3`、scaled `b9ae26593ce5ecff1249ef733d418d06b9614572330287d240509ce9f47755d1`。上述是既有工件識別，不是日後可隨意重建或使用其他版本的許可 |
| A | 收據 `d02e528eb5a3aef8503acbea7560a75b11c98b13da6da7951bc8d6d1e2ecd102`，末粗場 `2190190c12a8c36a50a502a8b958b23b4b0271ca56c79bd5c4d9d57baf3ecf93`，末 mesh `d8ce197d2c475bb0f142f473f8642f3698a2d777bc28ab01d49168282cc142e7` |
| B / C | B 收據 `8f932eaf10bcaaa2168641a1fbee6e97c9f2b5dca7e81726216dc46d311fb115`；C 收據 `eae47ec63cabedf4cf70d850bec61ce3888db1e20c127d987869d4d66bd67bc2`。兩者最終粗場同為 `f15fd083f148e51f7b4f2452e722e0571255ff8c295841ccb44d745de874c33a`、最終 mesh 同為 `c55a09eba6e26850bcf2b6ed16838070c8246e9510b045d86cc1457ff98d446d`；同一最終產物並不等於兩次獨立成功 |

**原粗幾何也有可見差異，不只有雜湊不同。** 直接核對上述兩份封存 report 的 `coarse_check.span`（格）：A [9.307019293308258, 10.933184519410133, 3.8310760781168938]，C [9.307019293308258, 10.109571799635887, 3.8310760781168938]；Y 向總跨度已不同。兩者封存粗面都是一個分量、Euler 0、static PASS、self_intersecting_links=0、unverified=0。[原粗面檢查與 span 定義](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/sections.cpp#L38-L65)。外包圍盒不是體積：同跨度可有不同內壁，不能據此判粗層是否超出 5%。

## 三處獨立紀錄、反駁與裁決

1. **N：網格發布之前就有差異。** 在原軸 [1.2,3]，A/C 都是 0 柱／0 位移，粗場 `142996019af4…`、原銷衝突；B 在這一步已 20 柱／.375、粗場 `0bd265b40b2c…`，不能說「三臂起始完全相同」。在同一擴孔有效軸，A 直接舊支撐（49 柱／1 格）；C 先做 0 柱／0 位移未補材探測，粗場摘要 `bc924f57fca7…`，中央壁厚 .849823 格卻在 z=−1 失守（.742876 < .75）。C 才按深度策略支撐 24 柱／.375 格，末粗場和末網格與 B 逐位元相同。[支撐→編輯→保存→抽面](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/sections.cpp#L74-L96)、[探測、重算及原銷衝突處理](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/sections.cpp#L183-L211)。
2. **Q：不能把柱數或最大 shift 解讀為材料體積。** [深度支撐](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/section_wall.hpp#L40-L61)只在欄位值實際更新時記加權最大值；[舊支撐](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/native/runtime/section_wall.hpp#L78-L104)先記提案最大位移，再逐點判是否改值。不能用「少 25 柱」或 shift 差，倒推哪區少了多少材料。每臂只有報告、最終 55,296-byte 粗場、最終 mesh 與量規。未保存配對的擴孔後未支撐原場本體／mesh、逐柱位移及鎖區內外差異證書；有摘要不等於有中間工件可重建反事實。
3. **I：已隔離的因素和不能排除的因素。** 同規格請求、原模型／量尺、有效軸／量規與末端身分可追。B/C 的不同啟動規則在本件沒有變更末場或末 mesh，故否決「先量測本身必然改變終形」。但 A/C 還同時切換了支撐策略；目前只能定位到控制分流後的支撐至粗場，不是單一參數、體素或面片的充分因果證明。現有拓撲／間隙通過僅屬原工程域與原輸出，不能推為任一改法的鎖區零漂移。
4. **原門檻不可互抵。** A/C 最終體積分別 .15170121244324158／.14063679840983467；[原比較函式](https://github.com/Yojui-Zhang/GENESIS/blob/146632de598423704d8fa1663f0d3ef40849ec25/scripts/study_support.py#L42-L71)給出凍結體積差 .07293556758847008（7.294% > 5%）、中心誤差增量 0 mm、中央外形最大徑差 .9948245 格，quality=false。A/C 最薄 1.540405／.793667 格；C 深度過不改保形未過。R12 的 9 件原足厚中 C 保留 8/9。[R13 此列](https://github.com/Yojui-Zhang/GENESIS/blob/ecae64269577d3eb3acecb2c6fba0d3b53d0b3fb/docs/results_reuse/r13_repair.json#L568-L587) KEEP 選 A；R13 自己的 11/11 原合格保留不能改寫 R12 分母，也不是 C 修復。R6 只按各自原身分對照，不以相同 seed、其他工件或全網格裁判冒充本件或真實讀數。
5. **Gemini 反駁與 I 限定。** AGY 1.6.3、Google OAuth、Gemini Neon (Low)，限縮空目錄、停用超額點數，未用 API 金鑰。只交流公開抽象的分母和因果問題；一個模型回合，13.08 秒。反例是：總回退到 A 可以使交付看似全部合格，即使新生成全部失敗。主控採納**分開列出全部嘗試、未經篩選的新生成、以及含回退的交付**，不得混用命中率。依 I 反駁，同一請求的內部嘗試可逐項列成本、失敗與路徑，但不是更多獨立樣本；歸因證據也不能因為三位研究者看同一工件而變成三個樣本。這次交流是設計意見，不是額外實驗或科學驗證。

**主控最終決定。** 接納有限定位與 B/C 的可否決對照；拒絕宣稱材料缺損原因已唯一確定、已跨過粗場層 5% 線、或新生成／實物安全已修復。未產生新的幾何、數值實驗或模型；R12、R13、R16、R17 的既有回條均不改。

**下一唯一問題。** 接納 Q 建議，用兩份原末粗場的衍生粗面比較 A/C 體積；接納 I 的限制：要先證明同源抽面與量尺可比、用原細面做正控。不選 B 作第三臂，不重跑生成。見 [R18-G2-D 專用限額、守門與判讀](DIAGNOSTIC_ENTRY.md)。本次只預登記；尚未抽取或計算粗體積。兩個可見截點不能證明全程第一次越線的位置、單一支撐柱或細化的因果責任。
