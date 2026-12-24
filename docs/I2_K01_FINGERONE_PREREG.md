# I2-K01 候補｜ODRI FingerOne 名義3R frame與精確point反推不可唯一（紙上預登）

**PAPER ONLY；尚未放行實作、下載原件到工作樹、build、執行或任何物理／世界提交。** 依 AL-1.4 §1（功能結構/精確數值核）、§2（SI座標、部件身份/來源/未知）、§10.1–10.2（正向模型與反向候選，等觀測不宣稱唯一），雙獨立方向審只選一個具身依賴的有限新候補：ODRI單FingerOne的**名義串聯三轉動關節**，用已有原生 frame/hinge 核核對正向與一個明確理想point完全反推兩解的例，不造網路、新solver、通用URDF/xacro importer、第二世界或正式控制。原本考慮SO101但不並開；V02整proposal跨request cache在現行ticket/ACL/live B96版本下不可重用（成功P後Brev推進，歷史同key不再喚actor，撤後stale無效；不碰raw或另造cache題）。GP P1/P2 metadata證據保持、P3/S01/SRC-G01/L07等HOLD不重開，不讀GP任何真值或使用失敗工具救分。此不是GP實機機構、正式G4/GSC、I4、多體、接觸、動力物理、完整I2、學習/自主因果或First Mind/Genesis驗收。

## 1. 確切外部來源（只公開text靜讀，不執行）及權責

來源 [Open Dynamic Robot Initiative / robot_properties_fingers](https://github.com/open-dynamic-robot-initiative/robot_properties_fingers)，commit `a1dfd635750ab9466e6dd5a421848819b1c62d7a`（tree `b085b3dcb407da7f071303bcbb422db3159320f5`、2026-04-13）；雙審之原raw texts SHA固定如下，本輪只以公開固定文本靜讀和獨立者已核byte pin，不執行任何上游macro、mesh、ROS套件、下載archive或安裝依賴。若後續獲准實作，僅依法取這四公開短text原bytes至專屬ignored custody，逐size/SHA及License先驗再靜態轉譯這個有限顯式名義串鏈；不動上游/本專案既有資產或World。超出下表的上游實體不能說已讀、已建或已驗。

| 精確原source（同commit raw URL） | Bytes | SHA-256 |
|---|---:|---|
| [xacro_files/finger.urdf.xacro](https://raw.githubusercontent.com/open-dynamic-robot-initiative/robot_properties_fingers/a1dfd635750ab9466e6dd5a421848819b1c62d7a/xacro_files/finger.urdf.xacro) | 1325 | `e2c595aefbd7ad85031c83765e27e86dc8250fbc17c7ebefc6207ae5e8c9b89b` |
| [xacro_files/finger_macro.urdf.xacro](https://raw.githubusercontent.com/open-dynamic-robot-initiative/robot_properties_fingers/a1dfd635750ab9466e6dd5a421848819b1c62d7a/xacro_files/finger_macro.urdf.xacro) | 9132 | `2028f807c951a7d86129b0326cc7c6e3f33dc6b6aa585649d7804b542eac54e5` |
| [xacro_files/macros.xacro](https://raw.githubusercontent.com/open-dynamic-robot-initiative/robot_properties_fingers/a1dfd635750ab9466e6dd5a421848819b1c62d7a/xacro_files/macros.xacro) | 1696 | `f96677a1308a88df47225d329182e70662e044ae0e6c46737fc86019c22728bc` |
| [LICENSE](https://raw.githubusercontent.com/open-dynamic-robot-initiative/robot_properties_fingers/a1dfd635750ab9466e6dd5a421848819b1c62d7a/LICENSE) | 1530 | `bee42992e9a635bc4e96be5b44d85ec8544a163131811a2d9d1205d7601c1aa7` |

BSD-3-Clause，©2020 Max Planck Gesellschaft；若保存或分發原件／衍生碼，原copyright、License條款與disclaimer需保留，不以作者名／機構宣傳或暗示實機背書。作者原模型並不等於實測物性或我們的生成資產。raw行參照依獨立者原byte line：main L4–9 rest方向對齊、L13 include、L20–23單finger未給suffix（macro預設空suffix）、L37–40固定base offset；macro L29–32兩個.16距離、L49–58單finger分支（holder/padding/mesh/tipmass），L96–99另固定holder，L166–169 tip fixed，L174–177作者明示limits待實機核，L179–184／187–192／195–200三轉動，L105 inertia TODO。公開文檔中的visual mesh RPY含π/2，但 joint origin RPY皆0，**不能把visual transform送進關節框架**。即使源含名義mass（一些作者假值、effort/velocity很高的宣告及inertia TODO），本研究不載入或使用數字、沒有實測材質、質量、慣量、接觸、實際行程/安全限、扭矩、致動器能力；全部物理屬性 **UNKNOWN/UNVERIFIED**，不可填0或當動力真值。mesh尺度、碰撞/視覺、holder及其局部幾何不在serial鏈證據內。另固定holder `finger_base_to_holder` 的 y=−0.02695m只是鏈外側枝，本題不建該枝或冒稱完整組裝/功能資產，未測mesh/完整RigReady。

## 2. 名義單串鏈來源及可重用實際kernel

右手XYZ、m/rad，根 `base_link` 的世界I（本紙指定研究frame，不稱實機校準），一個固定 `base_to_finger` 的 local translation b=(0,0,.34)m。三轉動來源 joint原ID/父子、其rest RPY0與 source軸及局部offset（不是mesh位置）：

| joint ID（suffix空） | parent → child | local origin xyz m；rpy | local axis／**作者名義角度界** |
|---|---|---|---|
| `base_to_finger` | base_link → finger_base_link | (0,0,.34) ; 0 | FIXED |
| `finger_base_to_upper_joint` | finger_base_link → finger_upper_link | (0,0,0) ; (0,0,0) | Y=(0,1,0)，q0∈[−π/2,+π/2] |
| `finger_upper_to_middle_joint` | finger_upper_link → finger_middle_link | (0,0,0) ; (0,0,0) | −X=(−1,0,0)，q1∈[−77.5°,257.5°]換rad |
| `finger_middle_to_lower_joint` | finger_middle_link → finger_lower_link | (0,0,−.16) ; (0,0,0) | +X=(1,0,0)，q2∈[−172°,172°]換rad |
| `finger_lower_to_tip_joint` | finger_lower_link → finger_tip_link | (0,0,−.16) ; 0 | FIXED |

輸入只使用以上**具名nominal值、source revision/identity與SI frame**；兩首pivot同一rest位置(0,0,.34)，第三rest(0,0,.18)，tip rest(0,0,.02)。local origins必逐一前乘旋轉，不把rest world位置當local offset或反序。每個frame保固定穩定ID（research-only，非existing world asset ID）、來源hash和父關係，m/rad、identity scale（不從網格尺度推回或改臂長）、local axis與rotation convention。未獲實機安全許可，所有姿態都是離線數值pose，包括作者界/大角度，**沒有硬體命令**。

原project可用底層為 `native/runtime/rigid.hpp` SHA `2fdb64a5fff715961a5fd8d9d4caeff0d5c807c623512bcf86da6679a69b4af3` (`Rigid::times` 組合，`hinge` 單位axis與角度範圍、Rodrigues及p−R p)；依賴 `native/runtime/layer_io.hpp` `6ee651dd14bcffc87a83f9bfb9e3336c87042f59d64d4f44a3fa296033b58817`、`native/runtime/runtime.hpp` `dc408e285a742ed8acee5adc286f108fa77577ab5978d2f3859ad433d0a07319`，jsoncpp既有（靜查系統pkgconfig版本1.7.4，未build）。`native/runtime/assembly.cpp` SHA `913d5e97b513ea24e7b1160ba9df8e1e6f2e4cd72f031cbcaceccd09c87f206c` 有父先於子、休止座標entry鏈及 `transform.times(hinge(...))`，但那是一組rest mesh/field坐標的replay/render/contact流程。`scripts/prepare_hinges.py` SHA `73b9d2e6d5a94f46f3a68c93fa420c98049aa7166055a01656e8f7452ef96e07` 原source為base/lid兩link，不能直接宣稱已做3R。`genesis_lite/world/geometry.py` SHA `4a4ec3ebda2fddf18027df90da6e8eddb82c1163145892fa5605ba46d218c8e2` `ReferenceGeometry.joint_poses` 有父center＋offset、父rotation乘axis rotation但無一般joint-origin RPY，故只此source全0 RPY適用，**不開一般URDF/World**。原程式皆不修改。

唯一候補實作（尚未允）：微型C++研究harness只引用原 `rigid.hpp` 的 `Rigid::times`／`hinge`，提供identity的Rigid translation local origin及`hinge(pivot=(0,0,0), axis/source limits,q)`（同原角度/axis檢查）。`hinge(p)` 的translation p−R p是對rest points的繞點變換，不是關節world frame平移；此處採local `T(origin).times(hinge(pivot0))`、明示chain，避免把global pivot直接誤解作pose。既有mesh/assembly工具不執行，不做第二solver/World/physics。每列輸出6具名frames：（base_link、finger_base_link、upper、middle、lower、tip）之3-vector position及3×3 row-major rotation（全binary64；position SI m），不生成mesh、GPU或渲染。由獨立Python純4×4基本cos/sin矩陣解析（不調原C++ hinge，也不重用其Rodrigues或rest-pivot變換）逐pose/grant核所有frames。C++只求forward，reverse是下列有限精確命題的數學證書/資訊策略，不另建通用IK planner。

## 3. 紙上強解析、反向證據與反例（固定理想域）

L=.16。定 q=(a,b,c) 用前述作者 q0/q1/q2，令 `B = Trans(0,0,.34)`, `D=Trans(0,0,−L)`, `R_y(a),R_x(-b),R_x(c)` 右手基本旋轉。串聯4×4為：

```
F_base=I; F_fingerbase=B
F_upper=B R_y(a)
F_middle=F_upper R_x(-b)
F_lower=F_middle D R_x(c)
F_tip=F_lower D
```

末端相對base的二段等長向量和為 `R_y(a)·[0, Y, Z]`，`Y=L[-sin(b)+sin(c−b)]`, `Z=−L[cos(b)+cos(c−b)]`。第一段向量為`R_y(a)R_x(-b)(0,0,−L)`。獨立強解析可逐frame/point完全追平，故工程成功也無方法優勢。特別不交換非交換rotation：`a=b=π/2,c=0` 正確相對base `(0,−.32,0)`，交換首兩旋轉得 `(-.32,0,0)`，位置差 `√2·.32≈.452548339959m`。對照同串鏈/來源的故意錯矩陣次序只作數學負控，不當另一實機或錯physics。

**完整逆證書僅一個符號精確point**：`P*=(0,0,.34−.32cos(π/6))`，約 `(0,0,.062871870789)`m，tip位置為理想觀測，沒有orientation或elbow及施力資訊。若整名義域中組合能滿足此**精確數學觀測**，相對base z為非0，x=`Z sin a=0`、z=`Z cos a≠0`，故Z非0且在a∈±π/2只可能a=0。由兩段同長向量夾角c，`||P*−B||²=2L²(1+cos c)=3L²`，得cos c=1/2；作者±172°界內只有c=±60°。此時cos(c/2)>0，前述Y/Z合成 `2Lcos(c/2)[sin(−b+c/2),−cos(−b+c/2)]`，必Y=0且Z向下，故`−b+c/2=0 (mod 2π)`；b的名義[−77.5°,257.5°]只容b=c/2=±30°。**所以整個此受限、理想精確point的逆集合恰兩解 q_A=(0,+30°, +60°)、q_B=(0,−30°,−60°)**。不是任意有限表把漏掉的解當不存在，也不聲稱對其他點或量化/有噪觀測有完整support。兩解的診斷真frame：lower/elbow position `(0,∓.08,.201435935394)`、tip orientation `R_x(±30°)`，tip位置相同。只額外合法elbow point可分兩候選，遮尺/未知不得填0或猜真q。反例point `P_out=(0,0,.01)` 相距base .33m > 2L=.32m，三關節所有名義角度皆無法達**理想精確位置**（三角不等式），不是單向錯姿或缺有限表解。另合法可達rest point `(0,0,.02)` 是**未在本反推証書內**的觀測，應 UNKNOWN（不宣稱全域IK或零解）。實際浮點forward對照用誤差界，不將±tol觀測集的近似候選宣稱精確逆完備；若要真sensor像素／量化毫米／噪聲、姿態全部約束，另需完整support與校準，現在UNKNOWN。精確代數證明來自作者名義幾何，不是已測硬體。

## 4. 最小固定工程矩陣（不造physics，每例獨立故障層先核）

**8 個合法forward姿態**（下表°只是讀者方便；request固定轉rad、unit=`rad`，不傳degree raw供kernel誤猜）。每一例6 frames，總48 frame，各3個SI position component和9個rotation element；另獨立證`||RᵀR−I||`每項、det₁、兩段長度.16m；primary精確數值 tolerance `1e−10`m與`1e−10`無量綱每元素／det/neither clip，所有合法frame都需過。F02/F05的q0=π/2邊界使用source frozen limit的同一rad bit pattern（不是各自角度轉換捨入或clip）；F05 q1=π/2亦用固定rad值。Python與C++獨立、source及control pins相同；真正forward結果未產生，不把紙上數字當已測。

| ID | q=(a,b,c) ° | 要否證的名義場景 |
|---|---|---|
| F01 | (0,0,0) | rest位置及所有R=I |
| F02 | (+90,0,0) | q0名義界、Y旋轉正向 |
| F03 | (0,+30,0) | −X軸向/局部origin |
| F04 | (0,0,+60) | +X軸向及第三pivot/固定tip |
| F05 | (+90,+90,0) | 非交換順序強負控（和上段交換矩陣差.452548...m） |
| F06 | (+20,−40,+70) | 非單軸混合/前乘/所有frame |
| F07 | (0,+30,+60) | 理想point同位之A（elbow負y、R_x正30°） |
| F08 | (0,−30,−60) | 同位之B（elbow正y、R_x負30°） |

**6 個拒絕要求**先固定：D01 原source hash/具名revision被改，D02 同合法pose request但顯式 `unit=deg` 錯tag（guard先拒；若數值誤填卻謊標rad，不能由值普遍辨識單位錯，不宣稱可拒所有此類情況），D03 同source id但名義−X軸被改為+X（來源映射錯，進原生前拒），D04 a=91°（rad轉後越界）、D05 b=−78°（rad轉後越界）、D06 c=173°（rad轉後越界）。D01–D03的獨立前置證為源/單位/axis差在外部研究loader實拒、**native invocation=0**；D04–D06前置證為source、unit、所有其他值合法，唯指定角超過相應作者名義界，下發原生，`hinge`拒且不能留下合法partial frame result。不泛稱物理安全或原source在實機不可能。拒絕語意硬門為「無合法post-pose」及指定故障層（raw monitor/入口是否被調用）；原生自由錯誤文字或任意細部reason labels只保原值，不用字符串拼寫差造假科學暫停，亦不可用早拒冒做後層負控。如果實作者要多測其他上界再先另登，這次**固定6**且不增例救分。

**6 個觀測資訊策略 request**與對照（純理想精確命題、不是硬體sensor、沒有World/遮蔽物理）：

| ID | 合法可見觀測（其餘全不可得） | 預期證據 |
|---|---|---|
| O01 | A的P*；elbow狀態 UNKNOWN | AMBIGUOUS_SET {A,B}（兩支） |
| O02 | B的P*；同完全UNKNOWN elbow | 與O01完整policy可見packet **逐byte相同**，同兩支；不讓branch/frameid或隱q洩漏 |
| O03 | P*＋A的elbow (0,−.08,z_elbow) | 對上述精確complete support唯一A |
| O04 | P*＋B的elbow (0,+.08,z_elbow) | 同唯一B |
| O05 | P_out=(0,0,.01)，elbow UNKNOWN | 精確NO_SOLUTION（距離上界證書，不靠表無匹配） |
| O06 | 合法可達rest tip `(0,0,.02)`、elbow UNKNOWN | 反推證書域外UNKNOWN，不能叫NO_SOLUTION |

研究觀測端對P*兩同位，先以以上exact數學命題構造**同一 canonical理想point representation**（其中同位浮點差僅是forward數值誤差待評；不借tiny差漏source branch），保完整觀測packet bytes+sensor status；elbow欄被遮**不傳其真值**，不把0當缺測；擇支/UNKNOWN者只讀合法point/可選elbow，不聽原pose cfg、source case ID、frame全部R或branch label。正向獨立C++/Python frame comparison和精確數學證書先證A/B實同位，再供候選過濾。若實做以名義**精確已登錄命題**的解析集合作為可比較候選，對合法ellbow只作同域匹配，不生成全域IK；O01/O02使用同一個精確canonical point packet（僅固定語意與坐標/合法UNKNOWN，不含pose／branch ID）；O03/O04同樣只允canonical精確elbow額外座標，無隱q/ID。僅數值近似的點不能當該完整精確反推證書域。沒有觀測權者不得用原全frame挑hidden q。強同資訊解析一樣是2/2兩候選、2/2唯一、1無解和1域外UNKNOWN；盲選固定A在兩同觀測中至少錯一支（不可辨，不假造prob或機率）。此是來源反向非唯一的**有界工程**，不是主動探索真機或從經驗學逆運動。全部結果留分母，不由哪個pose更好看的視覺挑測。

## 5. Freeze、短資源、收據與回退（目前只紙）

當前只雙獨立paper/主控比較，未授任何build/run；後續若允，才取得四pin text原件到私有source（總13,683B, source cap64KiB，無archive/mesh/真GP），只核靜態字句可寫有限顯式source manifest（含License、source bytes/line refs與穩定frameID），不編通用parser或調xacro。採最小C++17 jsoncpp microharness，用已有runtime header，不跑 `genesis-assemble` 或mesh/VTK/physics。依原未變pins先驗小型異根（人工單關節identity／shifted origin 非以上固定來源、數值与來源input）和實編譯/執行環境；異根不得提前執行8+6+6正式試件。人工fixture必先明示固定 IDs/分母及獨立故障層驗（不依字符串理由切分、不得將 early-deny 當 later-neg）；未通過不啟正式。使用者持續研究需求不取消這個break。正式源case、native harness/independent scorer、source metadata/精確觀測packets/矩陣及預登全hash freeze、雙審和明確主控GO後才**唯一主評**；僅工程全門完整再同版唯一重播，所有8+6+6＝20正式request/48有效frames、6拒的真監護與6觀測原包全同 canonical receipt（PID/time分帳）。若任何硬gate/time/resource/未完成即HOLD保全部原件，不另統計分數、修門或補跑。

預算每階段一CPU，外文本取得+前置≤30s、build與不相交異根≤30s各、主／唯一重播各≤10s、256MiB AS（實maxRSS分別記錄，若build必要更大須在凍前主控重新紙裁、不為正式結果補），單檔≤1MiB、每輪私證≤8MiB；所有原件/失敗工況與canonical report SHA保本機private，必要source/原作者License按授權保留，公開只來源、程式與有限匿名aggregate，不推無關raw/World。環境静查原jsoncpp headers存在，未編譯／執行、未驗工具。若原核不適配local-frame轉譯，直接HOLD而非另寫運動學solver或接觸物理；若證據達標只可收本具名nominal 3R與精確觀測ambiguity工程，不替代舊正式資產、G4或World權威，不能將force/control、mass/torque未知推已完成。所有S01/GP P3/SRC-G01等HOLD、I2/V02和First Mind/Genesis原驗收及main保持。
