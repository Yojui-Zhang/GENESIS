# VAC01 · 真連續虛擬馬達回饋下的有界在線適應／實際選動作（事前預登）

**PREREG ONLY / 0 CODE / 0 IMPORTS / 0 STEPS / 0 RUNS / 0 SEED。** 主控選定方案 I 下一個真模型 consumer 小研究。新分支自 VSI01 聚合收件 989eaf4ea06aa45dfd85bc9e7b36852d7a367391；不含 VSI01 未獲外發准許 raw 或 VRD02 專屬 seed/raw 備份 e2cc619，後者非祖先；舊案、本機原件、main及備份保存。僅既有虛擬 solver 加小型**純 Python 有界在線學習讀取器**，使用者核准此處的記憶內有限更新，不做神經模型訓練、外部權重、native bridge、Runtime、DB/IPC/實庫/P1 A–C/J2/ENV-AC02/A3/實體硬體或正式架構改造。既有 First Mind/First Genesis、M1/M2、HOLD及驗收不動。

## 唯一決策及多方反審

VRD01/VRD02/VSI01 已收虛擬 actual receipts、條件率及有限已知的馬達查詢家族。VRD02策略收益失敗，VSI01同資訊解析完全追平；不能再以一個新有限 support 表及固定兩步預測冒充學習。現行 [PROJECT_PLAN](../../PROJECT_PLAN.md)/[HANDOFF](../../HANDOFF.md) 要真合法私史、新動作選擇及獨立後果。此題**不重啟舊 source qualification**：個體用自身真命令後果的在線連續參數估計，在同一不 reset 的物理體內選下一個控制，能否比清空/固定/近期/簡單回饋基線改善真目標追蹤？同資訊連續強解析仍須報。不提供有限真假模式列表或預算外 history；實際 tracking loss 而不是分類表 coverage。先問有無真正合法 learned consumer 造成實際選擇／後果；失敗或已有強解，保留，收束。

原 native HorizonResidual 語意是延遲有界回饋，缺直接兩參數識別/方案 peek，跨語言編譯／bridge 增加成本和權限，**不宣稱本 Python 估計器等價該 native model 或正式接入**。不為此建通用框架。科學及數學獨立反方只接受短程具體受控工程；Gemini 本題純公開摘要／設計文字反審實際 exit0，警告用相同 bytes 強迫 FIFO僅2–4筆會削弱基線、應報可比10–20筆窗口、加入簡單回饋、quantization errors-in-variables、censoring、persistent excitation、windup、固定變換與 hidden roots 不漏洩；主控以同1KiB cap/近16完整 rows、PD/SNR gate、強連續 set-ID及 model-free增量控制採納，未把外部建議當新正式門檻。先預登、獨立反審，再精確程式封版及主控一次 GO。沒有此次實驗、演算法實測或工程結果。

## 唯一持續虛擬世界及私有觀測

沿用 VSI01 同一個 ReferencePhysics._animate 及合法 Joint/Motor/Keyframe。單一動態 Object body，rig Definition唯一 Joint(id=hinge,axis=(0,0,1),offset=(0,0,0),limits=(-1.5,1.5),inertia=1/8,stiffness=k,damping=d,torque_limit=.5)，Part tip joint-attached box offset=(1/4,0,0),half=(1/8,1/8,1/8),mass1,collision=True；root position/rotation/velocity/angular_velocity全0、scale1、mass1、dynamic、friction/restitution0、Motor(angle=0,speed=0,target=0)、初始motion空、無情緒驅動，World.dt=1/32、gravity0、ground disabled、lights=[]；無其他剛體/碰撞、無實體反應。每 paid tick 僅 set motion_start=t×dt 及唯一 Keyframe(time=0,targets={"hinge":u})，原 solver 真推進。effective Keyframe target/時間及 command事前提交另存，返回 Motor.target base0 不能冒充 actuation receipt。每個 arm只初始 mount一次，**24步間不 reset、重開 body、直接修改 θ/ω 或調整 solver**；外生 k/d改變由 assessor 在指定同一現有世界切點僅換 definition中的兩參數，actual root/θ/ω/base target/motion state與其他 world字段逐位核 continuity，無公有事件／phase標籤或 actor 取得世界。

known I=1/8、T=.5、dt=1/32、連續 public bound k∈[1,3]、d∈[0,1]；actor沒有六種/有限 hidden hypothesis 清單、沒有 hidden k/d、truth schedule/root/mode、未選作用或其他 arm。原 reduced motor公式 τ=clip(k(u−θ)−dω,−T,T)、ω′=ω+dt τ/I = ω+τ/4、θ′=θ+ω′/32。由初始0、|τ|≤1/2，對任何允許選擇與切換，|ω_t|≤t/8≤3，|θ_t|≤t(t+1)/512≤75/64<1.5；不應觸角度限幅。actual solver結果及 root/static/rig獨立 Fraction oracle（原 raw IEEE prepose為輸入、hidden 真參數僅 assessor）核誤差≤1e−10 rad/rad/s；超界、任何 physics錯配或不符必保留並停，不借 domain failure 改評分。

actor state量具：q=1/4096 rad 或 rad/s，θhat=q⋅nearest_even(θ/q)，ωhat=q⋅nearest_even(ω/q)，從**實際返回 raw**量化；格點 ±4800、±12288 可 signed16。獨立 verifier 可由原 IEEE rational bits重建 nearest-even；若真物理 oracle rational略有 float rounding，actual projection仍依真返回raw，不能把oracle expected grid當觀測。只有本人實際到達的量化 θ/ω、已選 u、付費 tick、當前 public goal、合法已到達 receipt 時點可進入 learner。明示缺失（付費仍計）不等於零、不更新、不回看未送達的物理狀態；actor 的已合法最後狀態過期時不能假稱 fresh。外生變更、原 actual raw及 score由 assessor 封存不向 actor回流。無敵意 sandbox聲稱，只是此隔離研究程式的 cooperative private interface。

## 固定根、控制及真行動

四對 efficacy families，各一 stable 與一 permanent-change（同初始真 rig／同任務、變前同策略應全史及world相同）。固定 assessor-only如下，t為下一步 actual step index1..24；所有改變在 step13之前、receipt12之後，actor只見自己先前資訊，不見切換marker，同名世界不重掛載。原 hidden parameter values 為確定性設計 quantum連續域內取值，**不**提供actor做候選表，不是獨立隨機樣本或 p-value。

|case|條件|初始 k,d|step13 起 k,d|
|---:|---|:---:|:---:|
|0|stable|1.25,.125|不變|
|1|stable|1.75,.625|不變|
|2|stable|2.25,.375|不變|
|3|stable|2.75,.875|不變|
|4|change|1.25,.125|2.75,.125|
|5|change|1.75,.625|1.25,.625|
|6|change|2.25,.375|2.25,.875|
|7|change|2.75,.875|2.75,.125|
|8|blackout control stable|1.25,.125|不變|
|9|blackout control change|1.25,.125|1.25,.75|

case8/9 是分開的**同史異果／缺測控制**，不入8 efficacy roots或收益分母。共同真 prefix、各同政策實際第13/14步後 quant receipt均 withheld（物理step真執行，paid且 evaluator raw照留）；actor只見 MISSING/付費及已選命令，沒有 pose/speed/future info。因無 fresh pre，step14/15全臂選公共 fallback u0，不以舊 pre 或 solver 隱藏狀態做模型決策；第15步後真 receipt送達，但 pre14/15未取得，不能 retrofit第15步學習。其 fresh state 可用於第16步，不能補第13/14/15 transition。共同完整 actor-visible history per同 arm 必至 command15 inclusive相同；實際第15 receipt若真可辨則是最早可能差異（若 quant仍同，保留未知，不迫造）。hidden change controls只測低資訊下合法不更新/不猜；不計策略勝負或獨立額外樣本。

每 case/arm 一真 mount，共10×6=60 trajectories、各24 paid ticks=**1440實際步**，任何丟失/no-change皆保留費用。前8 paid common excitation 為 u=[1/8,0,−1/8,0,1/2,−1/2,1/8,0]，g8=0（teach1..8 g=0；共同命令不由 learner選）；所有臂同實際初始資料，不是需要知道 hidden change 或評分輸出的訓練答案。步9..24 的當前目標 g=m/512，m=[1,3,6,10,14,17,19,20,20,19,17,14,10,6,3,1]；在當步前才 public GOAL，不分享 future goal或考核隱藏 truth，不因 k/d 重選，初始8付費資料照計總成本和來源。所有臂允許 action menu u∈{−.5,−.375,−.25,−.125,0,.125,.25,.375,.5}（同量具及相同1 paid tick），逐步選 u 先完整提交再實際 solver。只看下一步tracking的 public goal，無多步免費查證、規劃重播或未選 counterfactual labels。

六真臂固定順序 C=EW、E=clear、R=FIFO、N=nominal、D=incremental、S=continuous set-ID。所有 C/E 共同實際8步、同算法/合法 prefix，E於 receipt8完成後、決策9前明示只清除自己的估計記憶/統計量/eligible count，**不 reset 或改物理、goal、tick、合法目前 fresh state**，C 無 clear。逐 arm 獨立世界、模型與記憶，沒有跨 arm借票。E的實際第9命令與C比較時兩 arm preclear full wire、raw motor/current state/goal同一（差異僅 deliberately clear event），至少一 efficacy root 在這 exact cut 真選不同 command，否則不能宣稱個體經驗改變實際決策（不以兩條已分岔軌跡事後差異充當）。固定教學／清空事件及無 pre fallback如實標註，非自主意圖或隱藏告知規律反轉。

## 有界真 receipt 更新與連續基準（全部事前固定）

定義 d0 nominal p0=(k=2,d=.5)。在合法相鄰 actual delivered 前後狀態（初 mount為已知合法 pre）後，e=u−θhat，x=(e,−ωhat)，z=(I/dt)(ωhat′−ωhat)=4(ωhat′−ωhat)，只用自己的合法命令和量測。q-grid integer x_int=x/q，z_int=z/q。真 z torque的 quant 誤差 ≤4q，x feature與 k,d誤差 ≤(3+1)q/2=2q，合計 6q。完整合法 pair 且 |z|+4q<T 嚴格確定 unsaturated 時，|k e−dωhat−z|≤6q，可進 equality LS；若近cap／不能判定，**saturation-censored** 不向 EW/FIFO equality fit添加樣本，亦不把 z當未裁切真力矩。s=sign z，合法單側條件 s(k e−dωhat)≥|z|−6q，供 strong continuous set-ID，無 forced label。缺任一相鄰 actual delivered state、未來、重複、跨缺失 pre均不學，不排補；actor 確認 receipt ID/tick與 actual chosen command相符、唯一更新一次。EW只在有效 unsat新證據衰減，不因時鐘/缺測/near cap增加票或清空。case8/9 中 missing post13/14與missing pre15均不學，其他合法相鄰可學。

- **C/E exact EW**：G0,b0=0，n為初始／clear後只confirmed-unsat完整合法 pairs數。λ=15/16，G_n=λG_{n−1}+xx^T，b_n=λb_{n−1}+xz；存共同比例5 signed160 entries（G對稱三項、b兩項），G̃=16^nG/q²、b̃=16^nb/q²，每有效新 count n←n+1 做 G̃←15G̃_old+16^n x_int x_int^T、b̃同。沒有 ridge/標籤prior加樣本。|x_int|≤12289<2^14、|z_int|≤2052<2^12，Σ權重<16、n≤24 ⇒ |G̃|<2^(96+28+4)=2^128、|b̃|<2^126，signed160足夠不截斷。stored 5×20=100B + bounded n。實際算子 Python exact integer/Fraction，不新訓練權重／模型，不聲稱 native H1同算法。
- **R fair recent FIFO16**：保留最近16筆完整合法相鄰 transition (x_int,z_int,tick/flag，nearcap與unsat均按到達順序佔ring；missing不附加)，只以窗口內confirmed-unsat rows重新求無加權 G,b 的同一 constrained LS。沒有故意用「5個EW stats同 bytes」把強FIFO縮成2–4筆；λ15/16 在此24步短 horizon的可用歷史與近16條可比較，分報實際有效筆數／權重質量／ESS=(Σw)^2/Σw²、窗口可用樣本、存續bytes。沒有資料時同 nominal center。C/E/R 模型估計最小 F(p)=pᵀGp−2bᵀp，p=(k,d)∈R=[1,3]×[0,1]；rank0（b=0）取 nominal (2,.5)。rank2：G⁻¹b若在盒內及四邊各1D二次最小（夾至合法線段），比較 exact F；rank1 b在 G range，取非零 diag的 row·p=b_i，若與盒相交，所有最小點的閉線段上選**原 k,d 座標的歐式最近 nominal center**（投影夾到端點）；若線無交集，四個邊的 exact min，線性邊取端點、常數邊選最近nominal，F相等時同最小原座標歐氏距離。禁止看真參數作 tie、負方向不塞 prior vote或調λ。
- **N 固定 nominal**：使用(2,.5)，不學；**D model-free incremental**：last_u為實際前一 command（teach8=0），在 valid fresh state 時 u=clip(last_u+sign(g−θhat−dtωhat)/8,−.5,.5)，sign0為0，選擇本menu，無k/d模型。no fresh fallback u0時 last_u也記實際0；不補值。漂移項 θhat+dtωhat僅作控制律，d precommit標 drift-only或UNKNOWN，不聲稱 action-conditioned forecast。作簡單真回饋強基線，不刻意弱化它。
- **S 強 exact continuous set-ID**：最近16完整合法 transition（unsat2-sided及nearcap one-sided，missing不放），可行多邊形 R 交前述 strips（精確 Fraction／q-scaled integer coefficients）。若空，因可能變動按最舊一筆逐一移除再檢，記 drops，不標示已辨真切換；最新一筆+box本身矛盾即 INVALID。只條件地近時段同參數，切換後容許舊支持失效。streaming 枚舉 bounded box+≤32 strip邊界（最多36）所有不同直線兩兩 exact intersections，cross-multiply核所有不等式，含退化點/線段，bounded nonempty區域必有 vertex。對每候選 u，在量化 state中心的 linear torque k(u−θhat)−dωhat取 feasible vertex min/max，clip到±T。θ下步可行區間 θhat+dtωhat+(dt²/I)[τmin,τmax] **整段只擴一次** η=q/2+dt q/2+(dt²/I)⋅(3+1)q/2=17q/32（包含當前 state quantization 造成 torque誤差），不得另加±2q力矩造成雙重記帳。這是保守 interval under box/近期stationarity，不冒稱全狀態真機制 minimax。選 max(|lo−g|,|hi−g|)最小實際動作、同 tie；只在selected upper loss嚴格小於其他所有 candidate lower loss時記 witnessed conditional certificate，否則 epistemic UNKNOWN（仍執行其最小化動作），不等同普遍最適。

C/E/R/N 同一點模型 selector：對同 fresh量化 state及每 legal u，τ=clip(khat(u−θhat)−dhatωhat,±T)、θnext=θhat+dt(ωhat+dtτ/I)，選最小 |θnext−g|，exact tie依最小|u−θhat|、再數值較小u；不用未來goal/horizon/隱藏phase、真k/d、事後分數。S同樣 tie但 interval minimax；D如上。無 fresh全部 fallback u=0，不假造 θ/ω或 forecast。實際選擇前 commit該 action與 point／interval預測（有界 outward q存檔），d原件及合法 prefix可重建 exact rational selection，D drift-only不是 action預測。actor不能從 planner preview取得未選真後果。selected action真 step一回, 該 receipt後才可更新，與隱藏參數的 assessor真模型分離。

## 有效 rank/SNR 及量化效力

8 common excitation是實付不是免費先驗。對兩confirmed-unsat完整 midpoint rows x=(e,−ωhat)，δ=q/2，若 |det_hat| > δ(|e₁|+|e₂|+|ωhat₁|+|ωhat₂|)+2δ²則 robust rank2，不把 quant 當精確參數；第一行rest時更強為(1/8)(|ωhat₁|−δ)>0，但需兩合法足夠訊號 rows，非只以筆數判斷。用 normalized β=((k−1)/2,d)，Z=(2e,−ωhat)，對所有 n eligible rows A=ΣZᵀZ，ε=6q，t=4ε²n。SNR gate exact n≥2、A00−t>0 及 (A00−t)(A11−t)−A01²>0（A−tI positive definite；q-grid等價整數閾144n）。若兩相容β均滿足同模型同史誤差，||Z Δβ||≤2ε√n，該 gate只證 normalized compatible distance<1的有限識別尺度，**非精確學得參數**、未證真跨變點或含任意噪聲。robust rank與SNR均核，完整實際資料 insufficiency/nearcap/missing另列，不剔除任何實際 loss。每case/arm共同prefix8 hard gate；另以 assessor-only step13..24 的 actual legal pairs按 arm/root 獨立報 postchange rank/SNR，learner看不到分類。C在4 changed roots≥3/4須有 adequate postchange excitation 才可討論適應，否則 UNKNOWN／不採方法。這些門檻不是臆測真k/d，也不因任何控制不好調門或重新取樣。

## 全分母、損失及停止判準（固定）

8 efficacy roots 每 arm各16真追蹤步9..24，全部真付費（含8teach共24，48 efficacy arm trajectories，另12 blackout trajectories分開）。primary L=Σ實際 raw |θ_t−g_t| (rad)，不以 actor quant state或預測代換；step13..24 changed-post 分組；actual angular velocity error dt⋅|ω_t−(g_t−g_(t−1))/dt| 分報（g8=0），另 absΔθ/movement、max |ω|、root displacement、所有 paid ticks及有效/nearcap/missing-pre/post等數量。actual terminal θ/ω及最後goal誤差分報。不是最適物理控制、真功耗／焦耳或馬達實物安全。預測 interval/certificates/錯／未知分開；沒有隱藏 truth 補 cue。

硬 gate需工程全1440真步、60 mounts、actual raw/五步階 counters、同殼k/d-only切換和狀態連續、全部合法 updates/censor/d/f/預測 time-cut、觸發 clear及 full same-history控制符合；8-prefix rank+SNR hard；blackout兩根 per arm至cmd15全legal actor prefixes同，沒有缺 pre/post 更新、retrofit或猜出真標籤。若先驗物理失敗或缺原件立即停止保留 INVALID_INCOMPLETE/UNKNOWN，不改門重跑。

成本/記憶實際效益 gate：
1. C整體8根L9..24各相對E(clear)與N(nominal)至少5%下降（C≤.95×各自總量，分母0不能宣稱正益）；且整體不劣R(recent16)或D(incremental)。
2. changed roots step13..24 合計 C 嚴格好於E、不劣R；並需前述C≥3/4 adequate postchange excitation。4 stable roots 每根C−E的額外L≤1/128rad（single-step位移尺度），4 changed roots postchange每根C−R額外≤1/128rad；最差根、負例完全保留，不靠平均掩蓋。用此事前 absolute harm rule，不改門。
3. C/E 至clear之前合法史與真物理 state一致，explicit clear只動學習記憶；第9實際 command在相同 prior visible+physical current state至少一 efficacy root分歧（非等兩條軌跡自顧分岔才比較），才稱已學狀態能改同當前觀測的真決策。無分歧留負例，不照事後挑切點。
4. S強同資訊 continuous set-ID所有實際結果／成本與 C比較；若S更好或tie，無新算法增益。只勝clear等弱對照最多為狹義真記憶資料效益，不能宣稱普遍自主學習／最優策略。任何上述失敗／UNKNOWN、receipt缺失或hard gate fail，**不採方法、無 retune／新根／額外 arm／再跑**。結果如何都結束此小題；只由主控決定獨立新需求，不能擴張為 recurrence或大型模型訓練。固定 deterministic 4+4成對根，另2條件控制，沒有 p-value／一般泛化、外部真實或人格證據。

## 完整原件、logical memory與硬界（尚無程式）

每臂小型 actor 只用合法公共 state/action/receipt、固定 menu及上述 model；同一 **1KiB logical persistent payload cap** 計所有actor私有模型/索引/receipt時間/queue/counters/current/metadata，不是整個Python heap或相同實際bytes。EW五個 signed160固定100B、n≤24；recent/strong 16行×8B signed16 x_int,z_int（3×2）+tick:u8+flag:u8 =128B、count、可讀支援索引另計。估計值可從staged stats純重算，不藏額外記憶副本；精確整數/Fraction計算、中間polygon≤36邊界兩兩 intersections streaming、模型/記錄工作區與 Python overhead/RSS另實測，不把它稱 persistent memory。每eligible統計數值的 bound 如前；原始稽核或其他臂歷史絕不作 actor cache。測實際 logical bytes、窗口／eligible count、temporary compute、每臂paid ticks及進程資源；若需要增加cap或native bridge即 STOP/另議。

Actor 固定 public wire big endian >BHHhhhhB=14B：kind:u8、tick:u16、paid cost:u16、goal_q:i16、u_q:i16、θ_q:i16、ω_q:i16、fresh:u8。kind MOUNT=1、GOAL=2、CLEAR=3、COMMAND=4、RECEIPT=5、MISSING=6、END=7。初始MOUNT實際rest tick0；GOAL下一步public g、當時已付tick/當前合法fresh state（若無 fresh則θ/ω sentinel0）；CLEAR只E在已收到8後計數不變，非新觀測；COMMAND tick下一個 paid step、public目標與實際u、legal current state或unknown sentinel；RECEIPT 真量化post，echo u/tick；MISSING同已付費、theta/omega sentinel0 fresh0，**沒有實際被遮蔽 state**；END actual合法最後狀態，非隱藏score。GOAL/CLEAR只是context，不重投 receipt。對 missing post／pre，learner valid-update status由從實際 wire 到的時序推導，不能以 evaluator raw 偷補。

唯一 binary trace.bin assessor-only tag ASCII1B、case:u8、arm:u8 外層（actor永不給）。具體 fixed widths（所有 IEEE raw big-endian binary64，rig SHA raw32B，整數 big-endian）：
- b=3B，60 arm begin；e=3+14=17B，60×26+10 clear=1570 public events（每 arm MOUNT、24 GOAL、END，僅 E另 CLEAR）。
- d=3+tick:u16+goal_q:i16+u_q:i16+fresh:u8+pred_kind:u8+lo_q:i16+hi_q:i16+fit_count:u8+window_count:u8+rank_flag:u8=18B，1440。合法選擇及預測在c/真step前完整precommit；point/interval用 outward floor/ceil q範圍，獨立從此前合法wire與固定算法重算 exact rational argmin，非用範圍猜 decision。kind=0 UNKNOWN missing/no fresh；1 point；2 set-ID interval；3 drift-only(D的 ballistic θhat+dtωhat控制信息、不是chosen action物理預測)。UNKNOWN bounds0且明示kind；expert counters/rank不當真世界資訊。
- u=3+tick:u16+pre_receipt_id:u16+post_receipt_id:u16+eligibility:u8+update_flags:u8+fit_count_after:u8+window_count_after:u8=13B，1440。preID只有當fresh實收t−1（初始0），missing用65535，postID=t iff實際可見RECEIPT，否則65535。eligibility=0 missing-post、1 missing-pre（但 delivered post可成未來pre）、2 confirmed-unsat、3 near-cap/censored；若真正錯誤／無結論提前停止留partial不偽造u。update flags bit0 complete row appended(FIFO/Set-ID)，bit1 equality learner eligible fit(EW/FIFO unsat)，bit2 set-ID strip appended（可單側）；nominal/incremental無參數fit，clear event另e。不得給 actor evaluator外層 update records，不補13/14/15。
- c=3+public wire14+actual IEEE pre Motor θ/ω/base target24+actual root pos/vel48+committed keyframe target/time16+pre static rig SHA32=137B；即使actor pre缺，也保留 evaluator真 pre，但 wire只 sentinel，完整c先於實際 actuator設值／solver entered。
- r=3+public wire14+actual IEEE returned Motor θ/ω/base target24+actual root pos/vel48+actual returned Keyframe target/time16+post rig SHA32+independent quant-grid of returned actual θq/ωq (2×i16)+ok:u8+availability:u8=143B。物理oracle獨立從原 raw pre/hidden k,d/actual action重算θ/ω（允許原1e−10浮點界），再獨立 quantize 真 returned IEEE（near round tie不以 oracle預測 grid冒充真感測）。raw r對 blackout亦全保存實際返回和可見性0；wire MISSING不含實際state。ok1為物理投影和 oracle完整驗合，availability1才實際 fresh RECEIPT；ok0或更早故障不交付虛假或 MISSING替代成功，先留可得 IEEE/current/原因、未完整不偽 r。完整c、solver entered/returned、valid projections、實際 fresh receipts delivered五tier，另 missing marker delivered / no-pre update / valid learner更新分帳。完整寫入bytes與實體extent分開。
- s=3+step:u16+old/new rig static SHA(each32B)+old/new actual k,d(each2×IEEE8B)=101B，每5 changed cases×6=30，獨立 evaluator記在13之前；raw實際 k,d/rig digest只assessor，不 actor cue。rig SHA為 canonical JSON sort_keys,compact ASCII/no NaN 對 actual World.version/dt/definitions/environment/lights/camera及body除 mutable pos/vel/motors/motion/motion_start；非switch時相同、switch時只k/d允變且同一實體前後 θ/ω/base/root state不改（step12 post vs step13 pre raw exact）。原 base target0仍不等於 applied Keyframe命令。

完整上限: 1440×(137+143+18+13)=447,840B，b60×3=180B，e1570×17=26,690B，s30×101=3,030B，總 **477,740B < 1MiB**。trace writer fixed exact counts/width與bytes cap，每步 raw不用壓縮或變更文件，拒絕額外record或arm。滿足正常完整run時 physics五tier前四皆1440，fresh delivered 1416（兩blackout×6×2=24 measured-but-withheld post13/14），MISSING markers24；u status另計 missing-pre step15兩根×6=12，不retrofit。result最多60 arm summary，每canonical≤768B，全部header/source/counters/partial/error/syntax≤16,384B，總≤62,464B <65,536B；無逐步資料再抄入 result，overflow留bounded invalid manifest/部分原件。

單CPU、整體90s、8MiB；已驗研究 wrapper 87s timeout TERM+2s kill；child82s、capture84s、eligible85s，實際時間/stats須報，不能以VSI/VRD速度推證完成。6 fixed scratch files: trace.bin≤1MiB，其餘result.json/stdout.bin/stderr.bin/launch.json/resource.json各≤65,536B，原不可回升 per-file RLIMIT_FSIZE1MiB、RLIMIT_CORE0、4KiB block、私有0700、O_EXCL/O_NOFOLLOW 0600；6MiB+128KiB保守分配/目錄 allowance<8MiB。子只有 trace/result fixed writableFD及bounded pipes，父 cap overflow kill、核 exact names/inode/uid/mode/nlink/regular/apparent/st_blocks×512/hash／resource自身寫後final check與exit。原既有 CPython3.12.2 -I -S -B、既有 NumPy2.1.3/Pydantic2.14.4/core2.50.5等7 env metadata/source9依舊 manifest、原 process-local unprivileged Landlock fail-closed before dependencies + Python audit、ABI1 native truncate已知缺口，可信normal writer非host-wide quota/惡意sandbox。未需新安裝、native編譯/bridge、網路/GPU/host設定、實體機械或實庫；任何必要條件、超時、source/receipt錯誤即STOP留INVALID_INCOMPLETE、原件不清除、不重試。不得以實測前隱藏表挑根、換樣或調門；deterministic固定panel無seed。

SOURCE_MANIFEST.json機械鎖9原 project來源、VSI/VRD01實際 reusable/參考原件與 authority docs，code freeze仍需完整 exact hash sets，兩道獨立精確反審+主控另GO；結果包/任何外部完整原件備份須另有本案授權（舊VRD02 raw授權不沿用）。本預登0程式、0試驗、0實際切換。

當班技術 Dot → 主控｜dot/i1-virtual-adaptive-control-01｜base 989eaf4ea06aa45dfd85bc9e7b36852d7a367391｜真連續 motor consumer、固定24 ticks panel｜90s/1CPU/8MiB｜兩道獨立預登審查前不可 code/import/run。
