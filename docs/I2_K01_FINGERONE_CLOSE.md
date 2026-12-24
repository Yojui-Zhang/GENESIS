# I2-K01｜ODRI FingerOne 名義3R及理想精確逆觀測（雙終審有限收件）

**科學反方（i1_critic）與技術裁決（i1_adjudicator）雙獨立終審均為 `ACCEPT_NOMINAL_KINEMATIC_EXACT_DOMAIN_ONLY`，主控採納限域裁決；不授正式升級。** 唯一主評與一次原版重播原生自評同名且經原件覆核。 [紙預登](I2_K01_FINGERONE_PREREG.md) `3a862af`／澄清 `5885ae0`；[source與最小實作](I2_K01_FINGERONE_ENGINEERING_PLAN.md) `ff8ea9b`；[一次build與不相交8A](I2_K01_FINGERONE_BUILD_RECEIPT.md) `2289e41`。這輪只收既有原生frame kernel在一個**具名作者名義三關節串鏈**上的有界數值見證與明確理想精確點的完整反推資訊邊界。不是GP實機、通用URDF或逆運動學、真正感測器、學得運動模型、G4動力、GSC提交、可操作具身World、I4遷移或完整I2/First Mind/First Genesis。原main不變；舊停止點及驗收標準不變。

## 來源及工具

[ODRI robot_properties_fingers](https://github.com/open-dynamic-robot-initiative/robot_properties_fingers/tree/a1dfd635750ab9466e6dd5a421848819b1c62d7a)，原commit `a1dfd635750ab9466e6dd5a421848819b1c62d7a`，BSD-3-Clause ©2020 Max Planck Gesellschaft。四指定純文本13,683B（含原LICENSE）與逐原SHA保持，完整來源與line refs見原[固定binding](I2_K01_FINGERONE_SOURCE.json) SHA `28766e73f7e32bd5ea250506188218b21ea754ebb02297be2aa3a725e18a1b89`。僅一次公開短文本取回，保原LICENSE/credit/disclaimer，不暗示上游實機背書。未執行上游宏、ROS、mesh或取新資料。原source三關節local axis Y、−X、+X，joint RPY=0，固定base z=.34m，兩段L=.16m；作者名義角度界不是硬體安全限；密度、真質量、慣量、接觸、實際扭矩、可施力、真感測全部 UNKNOWN/UNVERIFIED。未建完整側屬、render或碰撞。只使用既有 `Rigid::times`、`hinge`，原3 kernel header SHA未變；native只計算名義frame，無World API或commit。Python獨立基本4×4解析作強對照；理想逆政策為手工數學證書域，不另建solver或學習器。固定20案例SHA `0e61e20f5146f377597f1331555f2a5c3097f26643ec5eb48517a9e7e0f26d30`，一次build binary SHA `abc781476d22286d125f37346407a281326fa3009511acb3cf6ad849fd255060`；源、實作、測例均維持原凍。

## 20/20原預登工程分母（每輪）

正向8姿態×6具名frame=48，所有3個position與9個rotation元素的native對獨立4×4數值差最大均0（576個frame component，非一般任意姿態的證明）；預登門1e−10。最大正交誤差3.3306690738754696e−16、det誤差2.220446049250313e−16；兩段.16m長度最大差2.7755575615628914e−17m。F01 rest tip真(0,0,.020000000000000018)m（精確名義.02）。F02/F05同來源上界rad bit pattern通過。F05真相對base `(-1.959434878635765e−17,−.32,0)`m，反序理想對照 `(-.32,0,0)`m，差 `.4525483399593904`m；旋轉不可交換。F03/04分軸、F06混合及F07/08兩支均逐frame核。終審另採獨立閉式公式核實兩輪全部frame，最大位置差1.11e−16m、旋轉差2.22e−16；正交3.33e−16、det2.22e−16、鏈長2.78e−17m，與原4×4 scorer零差分開記。

拒絕6/6：D01錯來源、D02顯式`deg`、D03錯局部axis由外guard拒、0native；D04 a=91°、D05 b=−78°、D06 c=173°真正進原生、exit1且stdout空、無合法post-pose。六個負例皆保其真input/輸出與故障層，不用自由錯誤字串匹配代替結果。D02並不表示能識別偽標rad的degree數字；名義角度可行不證實機安全。

**完全精確的限定點才有完整二支逆集合。** P*=`(0,0,.34−.32cos30°)`，約z=.062871870789m。相對base z非零且x=0，域內唯一a=0；距離²=3L²推cos c=1/2，c=±60°；向下且y=0與b域界求b=c/2=±30°。所以整名義域恰兩支 qA=(0,+30,+60)°和qB=(0,−30,−60)°，其elbow y=∓.08m、z=.201435935394m，tip orientation Rx(±30°)。真F07/F08數值與該位形證書一致於預登容差，兩肘實分離.16m。若僅有近似點／sensor尺度及誤差，完整逆集合可能不同，不可將本二支當成全部支援。強同資訊精確解析必完全追平，固定猜A在相同觀測兩支至少錯一，不是機率估計。

| 觀測 | 真回覆／見證 |
|---|---|
| O01、O02 | 同一canonical理想P*＋elbow UNKNOWN，不給隱branch／原q／poseID；完整input逐byte同，output亦同，兩次AMBIGUOUS_SET {A,B} |
| O03 | 合法A elbow點，UNIQUE_REGISTERED_EXACT_SUPPORT {A} |
| O04 | 合法B elbow點，UNIQUE_REGISTERED_EXACT_SUPPORT {B} |
| O05 | 精確point z=.01m；距base .33>.32m，NO_SOLUTION_ANALYTIC_DOMAIN（全名義角域的三角不等式證書） |
| O06 | 精確rest point z=.02m；真F01獨立已見可達，政策仍UNKNOWN_OUT_OF_DOMAIN，而非無解 |

全6/6觀測策略依註冊解析，2次模糊、2次唯一、1次證明無解、1次域外未知。這是**研究監護生成的理想精確符號觀測**；只在內層給合法點/肘欄，無真感測/遮罩硬體、無主動買尺或自行行動。精確域以有理數＋有理√3的canonical表示，不以binary64微差泄漏來源支。政策worker只接合法packet，沒有world/source讀權需求；可信進程隔離不主張惡意同UID安全。

## 原件、同版重播與資源

先唯一build 1.19s/158,256KiB RSS，8A人工 .15s/19,352KiB RSS，8/8與5真child。真主評 .41s/19,480KiB，重播 .41s/19,412KiB，兩者exit0；一CPU、10s/256MiB AS／每檔1MiB／每輪8MiB。RSS為`time`最大程序而非全樹；本輪沒有GPU、動力、模擬器、World寫或GP數據IO。全4原source前後SHA等。每輪11 native（8正常3拒）＋6 policy=17個真子PID，3外guard拒不叫native，17各異且兩輪PID集合無交集。固定原計數、未添補任何例。

- 主／重播兩份 canonical receipt **13,744B逐byte同** SHA `71789f6aaa82cd7d56a046b2ded275759e06c05c1e18643a8613250468ff77c8`；construction SHA `6005c41a03b606de9ca9f8b35a0ba6fae0da69e792406f24a187a38d33ae1c39`。內層77檔路徑同：59件canonical（I/O、guard、report等）全逐byte相同，17 child custody唯一變化真PID，另外processes.json按各輪實序。外層preflight pins、stdout/err/rc等，時間分帳未宣稱同byte。
- 私存source `runs/public-research-sources/fingerone-k01-a1dfd635/` 8件16,202B，manifest `37a612103e44dafc6b72d931572a47b28014ff00d79867e5cac88e0ebe034bec`；build＋人工 `runs/k01-engineering/ff8ea9b-build-artificial/` 44件49,863B，manifest `f9931fbc9ee0fee714da0bf25542ca0c7cc52b2eb5932265f526f209e8a76eb5`（5,548B）。
- 主 `runs/k01-engineering/2289e41-formal-main/` 82件41,421B，manifest `db7cdb610fbc2c5d26a71805ed54173f696776b6af74a8e27ec139d7dcfefe06`（9,857B）；重播 `runs/k01-engineering/2289e41-formal-replay/` 82件41,425B，manifest `113671350074f63b0d850e5e6e5ef8006786dfdd333d717c1651946465477d1d`（10,023B）。雙輪164件82,846B，不含兩清冊19,880B，實留雙輪102,726B；原tmp保存、私存逐byte核、gitignored，原data/IPC/raw未推Git。上述是實封物量，並非測得過程磁碟高水。主／重播各唯一一次，人工及build未重複。

## 許諾與停止線

完整操作/資源範圍見[build receipt](I2_K01_FINGERONE_BUILD_RECEIPT.md)，現兩輪名額已耗用，不再執行。回退指針 `ff8ea9b`（未編譯實作與source pins），`2289e41`（通過人工後的凍binary收據）；所有原件不可銷毀。雙終審「採用」僅接受具名名義3R local frame與精確反推證書，可作未來具身能力的必要條件而非完整具身。不得將手工強解析追平誤作學得方法、感測推理普遍化或任何部署／正式驗收。**停止K系列，不開同構K02或其他靜態FK toy；暫停新增正式試驗，直至有合格的真物理多步已知意圖與實際後果資料，或既有單一W內有真正新具身機制及合法獨立觀測，才由主控/兩審就實質缺口事前重新裁決。**GP P1/P2 metadata-only、P3人工HOLD（0真NPY）、S01、SRC-G01、L07方法、L02/L03、O05/O08、A3/P1F/R18-D等原停止線和AL/MAB原驗收全留。V02整proposal跨request cache之static NO-GO維持：live ticket/B版本及epoch使完整proposal不可跨新request重用；歷史同key只回收據不喚actor，不能當有效計算快取。L07候選模型未發布／不換部署；保存的聚合訓練收據不能作合法個別資料貢獻downdate，無新可證消費依賴不得以聚合權重假造個別撤回。恢復任何新題僅因新的實際需求與符合准入的證據，非重啟／換名重複原失敗；下一研究方向由主控與兩獨立審查另裁。
