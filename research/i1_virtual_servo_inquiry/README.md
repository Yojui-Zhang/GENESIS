# VSI01 · 虛擬伺服關節主動辨識與未見兩步後果（事前預登）

**PREREG ONLY / 0 CODE / 0 IMPORTS / 0 STEPS / 0 RUNS / 0 SEED。** 方案 I 的下一個不同作用機制工程資格候選。從 VRD02 最新相關聚合收件 ae78a74a9ecbafe94943bf28ab0f3724d3aba3ec 新獨立 branch；原 VRD02 完整備份 e2cc6190fdd3397a0cf97b79a6706805c47f866c 受專屬分支權限保留，**非本分支祖先**；不把該批 raw/seed 複製到新 ref。main及既存備份原封。僅數位、無 DB 的隔離研究，不開正式 Runtime/GSC 或 P1 A–C/J2/實庫/ENV-AC02/A3/實物/新訓練，不改 AL-1.4／MAB／First Mind、First Genesis 或 M1/M2 門檻。

## 問題、實際接點與反審

[現行 PROJECT_PLAN](../../PROJECT_PLAN.md) 及 [HANDOFF](../../HANDOFF.md) 指定不同機制下的等成本主動求知。VRD01 已收已知 AABB 路徑資料工程，VRD02 真自選回饋與熟悉 cue 條件率更新可驗但 C/P整體平手／同率代價 FAIL、策略不採納，不能改門檻、換 seed 或再跑 route recurrence。[I1未見操作](../i1_unseen_operation/README.md) 已驗 Decimal 多規則之未見輸入資料診斷、非當前主動辨識新資料；R15、M05–M06、BP 等舊合成／私史題不重做。此案唯一新增實際接點是現有 **genesis_lite/world/physics.py::ReferencePhysics._animate 的有飽和及狀態依賴的關節馬達**，能否真產生個體按自己私史選不同探查的資料，並事前預測不同於教學與探查的實際連續未見兩步結果；某些 hidden damping 即使額外探查也不能分辨。若同資訊解析已完全解題，只收新機制下狹義數據工程，不冒充新學習演算法、物理世界真理、人格／意識或自主策略勝利。

唯讀核 contracts.World.dt 上界 .05，故使用合法 dt=1/32（不用初構想 .25）、一自由度 Joint/Motor/Keyframe，既有 ReferenceGeometry 改角／AABB 計算，實際 step deep-copy / update / validate。它是減階 hinge servo，無外部物理校準、無真彈簧黏滯量測，不能代替 A3。現成 inquiry.allocate 依離線三分類六欄 trace，active_view/ReceiptMemory 按速度 variance 回條，非本馬達接點；不偽造那些 input 或接正式 consumer。只需小型隔離 support-set reader，既有 solver 產生實際模型後果。對照過替代方案：co-motion/省略作用紙案若固定 WAIT 就能解答，不符兩合法私史須有不同有益查詢；尚無合適新 caller，NO READY，不開面板。

科學、數學兩獨立 Dot 唯讀核定上述有限家族可行、解析強基準及控制對照，只准此窄資料源。Gemini 針對此 servo 摘要反審實際 exit3/deadline_exceeded/retryable=false，**NO REVIEW**，不重試、不補造意見；較早 JEPA 摘要反審實際 exit0 的通則（精確 Bayes／非語言強基線、罕見因果記憶保留）仍提醒不能以已知表示替代回條。主控選定唯一本題，後續 code freeze 和單次實驗另經兩道獨立審查及明示 GO。本預登不包含程式或已實測結果。

## 固定世界、隱藏候選及真後果

單一動態 Object「body」，共享一個 rig Definition，唯一 Joint(id=hinge, axis=(0,0,1),limits=(-1.5,1.5),inertia=1/64,stiffness=k,damping=d,torque_limit=T)；parent root、joint offset0，Part(id=tip,joint=hinge,primitive=box,offset=(1/4,0,0),half=(1/8,1/8,1/8),mass=1,collision=True)，沒有其他身體、關節或牆。Object root 位置/旋轉/速度/角速度全0、scale=(1,1,1)、mass1、dynamic=True、restitution0、friction0、初始 Motor(angle=0,speed=0,target=0)，motion空、無情緒驅動；World.dt=1/32、gravity=(0,0,0)、ground_enabled=False、無燈/額外作用。無平移或其他碰撞、無隱藏分數通道，絕不改既有 solver 或手動設 motor angle/speed 製造答案。每 paid tick 只設定 motion_start=下一 paid tick × dt、恰一 Keyframe(time=0,targets={"hinge":signed_u})，由 ReferencePhysics.step 真返回角度／速度。注意原碼使用 keyframe effective target 推進，但返回 Motor.target 仍為原 m.target=0；**不可將返回 Motor.target 誤當已施用 Keyframe 命令回條**。保留事前 command target/時間、actuator實際設置斷言、返回 keyframe、實際 Motor.angle/speed 與原 base target。root 平移/速度固定、rig靜態參數/原本情緒等無改。任一不符為工程負例，留原件。

全部個體公有**候選假說集合**六個參數組（不是 actor 真模式標籤），同初始已知 I/dt/限制及合法 control commands，未知真 k/T/d，uniform compatible support，不提供 evaluator id 或真隱變數。hidden fixture由 assessor 固定如下；case0..5 使用 sign+1，case6..11 為相同六組 sign−1，原樣鏡像、不當12獨立樣本、無種子。actor public sign 只是已知指令方向，沒有機制資訊。

| 裁判 mode index | k | T | d | 教學 u=.5 (θ512,ω16) | 低 probe .25 | 高 probe 1 |
|---:|---:|---:|---:|:---:|:---:|:---:|
|0|4|2|0|(64,64)|(32,32)|(64,64)|
|1|8|2|0|(64,64)|(64,64)|(64,64)|
|2|2|1.5|0|(32,32)|(16,16)|(48,48)|
|3|2|2|0|(32,32)|(16,16)|(64,64)|
|4|6|3|0|(96,96)|(48,48)|(96,96)|
|5|6|3|.5|(96,96)|(48,48)|(96,96)|

以上是**事前獨立物理推導預期**而非 solver 結果；sign−1同一 signed torque/angle/speed的鏡像（乘−1）。所有量在 angle limit±1.5（θ512=±768）內，target ±1內；actual motor projection θ512=512θ(rad)、ω16=16ω(rad/s) 的整數對，原 IEEE raw doubles 同時保留、以≤1e−10 rad / rad/s 驗與獨立期望及合法整數格點相符；不因不在格點而任意裁切。教學及 probe 從 rest 單步，θ512=ω16 是 dt/I 與尺度定義的結果，不是同時量測不同真資訊。

獨立力矩公式（zero gravity I=1/64）：drive=clip(k*(u−θ)−d*ω,−T,T)，ω′=ω+dt*drive/I，θ′=θ+dt*ω′；本題不應觸角度限幅或碰撞，若超出即停。候選 exact dyadic integer 表示：u512=512u、T512=512T、d_num=2d；drive512=clip(k*(u512−θ512)−16*d_num*ω16,±T512)。對允許序列 drive512整除16，ω16′=ω16+drive512/16，θ512′=θ512+ω16′。若出現非整除/域外，不勝任要 STOP，不能捨入猜答。獨立 verifier 另一 Fraction物理式（不調候選整數 helper）逐 actual command對照 raw θ/ω、動作前已承諾的可識別性與預測。actor hypothesis list只能用公開候選表的位置，**絕不給真 fixture/index/group**。

## 個體觀測、費用與無答案回流的主動求知

四臂 genuine worlds，同一 case 的隱藏 rig固定、所有 phase 從相同 rest 依法明示 RESET。actor只收 public sign、phase、paid tick/cost、本人合法命令target、實際 θ/ω receipt 及自身以前合法史、已知候選族；無 World/definition參數、rig hash、真 config/group/mode/ID/seed/evaluator 或別 arm。四臂使用同一公開假說集合；僅 query選擇不同：

- **C 主動**：用合法 teaching receipt過濾六個 compatible hypotheses，枚舉每個允許探查的預期 receipt，按結果分組。均勻於目前 compatible H：若分組 cell 中所有假說的**完整事前未見兩步軌跡**都相同，該 cell可辨；分子為可辨 cells 的 hypothesis數之和，分母|H|，選期望 full resolved mass 最大的 query。不能按已知答案／root group 選；固定 tie 選低（包括模式4/5兩探查皆0，仍付一次費）。實際真 probe 必須由 solver 生成，收到後只刪不相容 hypotheses，不新增不存在的 receipt。不是從零學 k/T/d。
- **L 固定低**／**H 固定高**：各一與C相同付費 query；用相同合法模型 support/prediction。**N 無 inquiry**：同樣明示 query phase rest reset、同樣一決策時點、提交 no query/zero付費，然後下一 phase，沒有偽造未選 probe receipt、免費取真值或 paid WAIT。N 少一 query step但相同 phase/明示 reset次數，作少一查詢參考，不稱同成本。
- **等概率隨機參考**：每個 deterministic case已實際執行的 L/H outcomes 按各1/2 exact expected score（含費用），不挑方向或調權重。兩固定世界的行為已實付／實收；**不是另外執行的隨機個體或新 arm**，無種子、無未選作用補造。強同資訊 verifier用獨立 Fraction support 枚舉相同兩 query分組與預測，驗C選擇、其餘三臂實際選擇下的預測，不另造第五 arm；與C tie為預期，未證新算法。
- 每臂教學 phase：reset rest，公開指令 sign×.5 一步付費，完整合法 receipt；結果後才知道相容集合。Query phase：第二次合法 reset same rig/rest，公開可選 signed .25或1，record decision/support及 actual command先於 step。無第三探查、不可事後補標、無 truth label。Heldout phase：第三次合法 reset same rig/rest，所有臂固定同一未見 continuous sequence sign×.375、sign×.875 各一步；**在第一步前同時 precommit step1/step2 預測的 θ/ω 或 UNKNOWN，含 full trajectory是否唯一**。第二步從第一實際返回狀態續走，期間不可 reset。第一真 receipt正常交付但不許更新第二 forecast，不回填或重做。所有臂評分目標/兩 actual targets一致，探查作用不偷偷改 heldout起始狀態；只有教學合法史與真 query receipt可造成差異。明示 rest reset只研究固定機制的可重驗，不等於角色／rotor一直無中斷持續性。

## 真 heldout 預測必要負例與事前判準

正 sign 的兩步預期 actual motor state（θ512、ω16），負 sign精確鏡像：

| mode | step1 u=.375 | step2 u=.875 |
|---:|:---:|:---:|
|0|(48,48)|(160,112)|
|1|(64,64)|(192,128)|
|2|(24,24)|(96,72)|
|3|(24,24)|(101,77)|
|4|(72,72)|(240,168)|
|5|(72,72)|(213,141)|

模式0/1 teach identical，高 probe仍 identical，**低有資訊**；模式2/3 teach identical，低仍 identical，**高有資訊**；模式4/5 teaching、兩合法 probe任一、heldout第一 actual receipt皆 identical，第2 actual command 才因非零速度有不同 damping後果。C在此對根兩 probe值皆0，tie同選低，直到heldout第2 actual receipt前整段 public wire bytes完全相同（相同 sign、reset、成本、預測決策、已付動作及回條），第2 actual state必不同；full和第二步需事前 UNKNOWN，第一步所有假說同意，應回答已知。固定 H/L 的無資訊對亦按其完整合法史留 UNKNOWN。N 有相同 teaching ambiguity，不允用全局參數補足。不得由第一heldout真結果更改第二承諾。

逐個 actual endpoint 只有所有相容候選對該 θ/ω完全相同才已知，否則 UNKNOWN；full trajectory兩 endpoint皆唯一才已知。真值評估是實際兩 step returns，不用 hidden mode 或獨立 oracle expected 數字代替真試驗結果。未驗／錯誤／棄答分列。

| 每6個原 mode（每 sign各一組） | full known / unknown | 個別 endpoint known / unknown (12) | 每 arm paid ticks |
|---|---:|---:|---:|
| C（及同資訊解析） |4/2|10/2|4|
| L 固定低 |2/4|8/4|4|
| H 固定高 |2/4|6/6|4|
| 等概率 L/H exact mixture（未另執行） |2/4 expectation|7/5 expectation|4|
| N no inquiry |0/6|4/8|3|

全部是**pre-outcome 結構預期**：wrong known=0，正負 sign各鏡像核對、12 cases 加總 double coverage（不是12獨立機制，無 p-value）。C兩種不同合法 prior histories真選兩不同 probe，強同資訊 parser應 tie。工程 gate：所有180 planned paired steps及每 arm真合法 receipts/types/count/time、相同 hidden rig/static/reset、獨立 Fraction actual值／選擇／支持／兩預測、全 C同資訊選擇、無漏洩、全根 ground truth由实际已選步驟產生、鏡像及完整同史異果對與零錯知通過，各預期 coverage一致。任何 missing、source、format、actual solver mismatch、resource失敗即 INVALID_INCOMPLETE 或對應 UNKNOWN，無 rerun、無調參。

即使 C 嚴優固定、exact uniform reference和N coverage，C只1同付費 query，N只3 ticks；低/高 motor movement及物理 effort不同，**只能論此等價 command tick budget 下識別有用／無用查詢**，不證真能量或行為收益。各 paid command實際 abs Δθ、實際 ω各步或max、root displacement、ticks/count 分報；如需要 torque/work推導只可標 model-based，非實測焦耳或真機械成本。不用任意效用權重把預報和能耗混成勝分。因同資訊解析本即足以解已知族，**最多 ACCEPT 新機制取數工程，策略／算法升級一律 NO ADOPTION**；任何不同結果不補考。未知模型或 learned表示需新獨立需求及准入。

## 原件 schema、資源及 once-only（未程式實作）

12 cases×(C/L/H各4 paid steps + N各3)=**180 actual solver steps**；case0..11各4 arm runs=48 arms；每 arm三明示 rest RESET，共144 mounts，其中N的12 query phase為空（同決策機會/phase）。48教學、36付費探查、96 heldout步。公共 actor packet固定 big endian >BHHbBhhhB 14B：kind:u8、tick:u16、paid_cost:u16、signed direction:i8(±1)、phase:u8(0教學/1探查/2heldout)、u512:i16、θ512:i16、ω16:i16、known:u8。kind RESET=1、CHOICE=2、FORECAST1=3、FORECAST2=4、COMMAND=5、RECEIPT=6、END=7。實收角/速度、已選 target與合法前狀態、paid ticks為可見；forecast known0時θ/ω放0（明示UNKNOWN，非真0），known1有唯一預測。RESET真 rest target0/θω0；CHOICE signed .25/1或0(N不查)，在 rest；FORECAST target及預測值於首 heldout command前寫；END 表真流程完成，不是假 label。公共事件/指令/回條依序交 actor，不給 assessor id。此非正式接口。

唯一路徑 binary trace.bin evaluator-only外層每 record固定 tag:1B、case_id:u8、arm_id:u8（actor永不見）。各寬（IEEE皆 big-endian binary64，rig SHA raw32B）：
- b=3B：每 arm begin。
- e=3+14=17B：每 arm 3 RESET、1 CHOICE、2 FORECAST、1 END共7；兩 forecast在 heldout第一 command之前完整提交再給 actor。
- d=3+support_mask:u8+den:u8+resolved_low:u8+resolved_high:u8+chosen_u512:i16=9B：每 arm query precommit，完整寫在 CHOICE/付費 command前。mask是相容**公有候選**（非真暗藏ID），den=|H|≤6，score exact uniform mass分子；fixed/no query as declared，從此前actor wire重建。
- f=3+support_after_mask:u8+full_known:u8=5B：每 arm heldout precommit支援及 full-known；在兩公共 forecasts與任何actual heldout之前完成，不得事後改。
- c=3+wire14+pre Motor θ/ω/base target IEEE24+pre root position/velocity IEEE48+committed keyframe target/motion_start (t=next tick×dt) IEEE16+static rig SHA32=137B；完整 c提交先於 actuator設定及 solver entered。
- r=3+wire14+returned Motor θ/ω/base target IEEE24+returned root position/velocity IEEE48+returned keyframe target/motion_start IEEE16+static rig SHA32+independent expected θ512/ω16 2×i16+ok:u8=142B。保存 accessible raw、root stationary、same rig/static、command provenance，合法可投影且 oracle mismatch可寫 r ok0不交付；更早 solver/body/static/projection失敗沒假 r，current partial保留可得 IEEE與不可得原因，不冒充 base target=0 是 applied cmd。完整 c、solver entered/returned、valid r、consume delivered五 tier及完整寫入bytes分開、實體extent另核，保留任一partial尾端。

rig SHA 用 fixed canonical JSON (sorted keys, compact separators, ASCII/allow_nan=False) 對實際 World.version/dt/definitions/environment/lights/camera 及 body model_dump 除 position/velocity/motors/motion/motion_start 的其他欄（含rotation/angular velocity/scale/emotion）計 SHA256；前後及同arm三次 rest reset／同case各臂一致，獨立核 planned static parameters；actor從不收digest。Motor θ/ω/base target 是真 pre/post raw；effective Keyframe 設定在 solver entered前依已提交 c 的u/time核實 actual targets/one keyframe time0/elapsed0，returned motion另原樣保存。不用 Motor.target判定命令。真 k/T/d 只在 evaluator fixture構造和 oracle；原件 evaluator與actor view分開。

完整 c/r pairs=180×279=50,220B；b48×3=144、e336×17=5,712、d48×9=432、f48×5=240；總 **56,748B** <65,536B raw normal cap；每完整寫入前核 per-tag counts/width/cap，不靠壓縮。result最多48 arm summaries每 canonical≤1024B，加header/counters/manifest/partial/error及array separators≤8,192B，總≤57,344B <65,536B；超限留 bounded invalid partial。無額外 arm/episode/type/image/視頻/DB。VRD02 16,182步33.62秒是已知同主機不同機制估計參考、不是本案時限保證。

單一核准 launcher另案精確 code freeze；單CPU、整體90s、8MiB；原VRD01 cooperative shell 87s timeout TERM+2s kill、內82s child/capture84s/85s eligible。6固定私有0700 scratch 正規文件 trace.bin/result.json/stdout.bin/stderr.bin/launch.json/resource.json 各 O_EXCL/O_NOFOLLOW 0600；正常各≤65,536B、不可回升 per-file RLIMIT_FSIZE1MiB、RLIMIT_CORE0、4KiB block；6MiB+128KiB保守 allocation/dir allowance <8MiB。子只有 trace/result兩 fixed可寫FD+bounded pipes正常出；父 pipe cap65536溢出kill，原檔 identity/uid/mode/nlink/name/regular/apparent/st_blocks×512/最後resource自身 audit和exit；全部原件保留不清理。

既有 CPython3.12.2 -I -S -B與同 numpy/pydantic deps/舊 ENV_MANIFEST、原genesis_lite九 source hashes；原 guard process-local fail-closed Landlock + Python audit，可信native deps、ABI1 native truncate已知缺口、不稱 hermetic／host-wide A–C quota。不改 host設定/權限、不裝包、不用網路/GPU/外部模型/實體機械/P1權限。若必要前提不符、權限不足、超時、原件不全，STOP留 INVALID_INCOMPLETE或未驗，不重跑／換環境。沒有種子；exact random參考僅兩真 fixed arms，不新取資料。SOURCE_MANIFEST.json 機械列 base immutable九 project來源、可重用已驗VRD01 guard/launcher/env/原工程參考、聚合VRD02/舊未見輸入及authority文件。未 exact code freeze 及兩 reviewer、主控CLEAR前不 import/compile/執行任何研究；再另 GO一次。事後獨立 auditor只能重建 raw bytes及預登方程/費用，不重跑solver；本批原件若需 Git或外發須有**本批**明確授權（舊VRD02 raw許可不可跨branch）。本次未生成/提供任何raw。

當班 Dot 技術→主控｜dot/i1-virtual-servo-inquiry-01｜base ae78a74a9ecbafe94943bf28ab0f3724d3aba3ec｜預登待兩道獨立精確審查｜0 code/import/step/run｜原架構及所有 HOLD 不變。
