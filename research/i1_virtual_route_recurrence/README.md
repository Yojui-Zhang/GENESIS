# VRD02 · 個體自行付費取得線索條件的復現經驗（事前預登）

**PREREG ONLY / 0 SEED DRAWS / 0 CODE / 0 IMPORTS / 0 STEPS / 0 RUNS.** 主控在 VRD01 唯一實測及三方原件審查後選定此新題。從已接受的 `1b96a43ce67453e10aa59d083ce2996d7072ecdb` 建之新專屬分支；原 VRD01、main、備份與正式架構不動。AL-1.4 及 I1 authority 各 HOLD 不自行解除。這是小型**虛擬因果取數／個體線索條件率更新和行動選擇**研究，不是 AL-1.4 的正式 I1/M1/M2/First Mind 或人格、意識、人體心理、真實世界泛化、部署、P1 A–C 或 J2 放行。

## 唯一問題及決策價值

VRD01 已確認既有 ReferencePhysics 真模擬後果可作有界私有 receipt，固定近牆 Q=28/38、直接 D=36；固定 label 分配與單次解析不能當成學習，不再重跑。此案只問：當同一可見線索 X/Y 與當前近路是否真的復原存在未知且穩定、根特定的條件率時，個體能否由**自己選擇、完付代價、真交付的 probe receipt**更新各線索率，並在同資訊下省下後續真模擬行動成本？D 繞行能達標卻不揭示未走的首選近路，不能把它成功當成近路成功/失敗的一票。

前案 R15 A2 及 I1-M05/M06 是私有觀測／記憶及有限機制辨識、來源撤除；VRD01 是單純確定性回程及資料工程，不含未知條件率、自選 censoring 後的反覆更新。此案新增有明確 consumer 的逐 episode 自選取數，非再證相同 route geometry 或把合成勝分當真認知。同資訊最小可解 baseline 就是下述 model-based Beta DP；不建新神經模型、長期記憶框架、人格／老化參數、moving gate、額外探測、多通道或新物理。若簡單方法不足以改變後續決策，留反例，停，不調參或重抽種子。Gemini 事前反審（實際 exit0）支持單一條件性 partial-feedback 問題，警告固定已知 generator、小樣本、同率 null cues、不可泛化；三 Dot 技術/科學/數學審查另留。這些尚非本案結果。

## 固定世界及真正觀測

沿用 VRD01 固定格點條件及原 ReferencePhysics，不改 genesis_lite。單位 L=1/32m，tick=1/32s，無地面、重力0、body AABB half=(1,1,1)L，速度 cardinal 1m/s、restitution0、drive_acceleration64；每 paid command 只設其下一合法 motion target，實際位置/速度由現有 backend.step 返回。中心牆 x0,y8 half=(4,1,1)L；非首選側 x=-side*6,y8 half=(2,1,1)L 永在；首選側 x=side*6,y8 同尺寸牆在 B（假復原）而不在 A（真復原），不使用 late-y12。活動路線 x±6/外側x±10 有一格側向淨距，y6剛接觸合法，並非全域最短或連續物理。每 episode 重新掛載起點 (0,0,0)，明示一次 RESET；中間不可重置、跳移、回復阻擋代價或查未選路。

所有臂先做完全相同的四個真教學 episodes：A左、A右、B左、B右，各先6個側向後14個上，共80 paid ticks。實際 A 首選側 y14、另一側 y6，B 兩側 y6；只據合法端點辨識首選側與已校準近牆家族，**不是 X/Y 條件率的資料**，不可免費把教學真 A/B 當 p_X/p_Y 的成功/失敗。每臂獨立 World/actor memory；重複教學不當獨立根。教學成本實際記80 ticks、56L/24阻擋，若未符合必須停止保留原件。

返回的 actor 只見 public cue X 或 Y、自己的 pose/tick/paid cost/command/receipt 公開 wire；不見 hidden current A/B、p、seed、schedule、根/臂/fixture ID、真值標籤、wall/World、別臂、未選路、真分數、未來 cue outcome。它知道事前公開的有限 horizon 及 cue 交替，可計算當前 cue/全部剩餘 episodes；不是先看到未來世界。每臂入口固定 policy mode，不作 hidden config feature。只有以下等權選擇：

| action | 實際已付順序（從當前真 pose 出發） | 真 A | 假復原 B | 合法 posterior 更新 |
|---|---|---:|---:|---|
| Q | 首選側6格，再上8個 paid command（固定14 tick macro，不許提前停止）；真 y8→上8、回6；假 y6→外側4、上10、回10 | 28 ticks / 28L / 0 blocked | 38 ticks / 36L / 2 blocked | 宏完成且實收 y8=OPEN、y6=BLOCKED；僅此 lawfully observed outcome 一次 |
| D | 固定左外路10、上16、右10，沒有 probe | 36 ticks / 36L | 36 ticks / 36L | UNKNOWN，0 votes |

所有 command、阻擋、已付 probe 及繞路、所有初始教學皆計費；tick 和實際位移 L 分報，非焦耳或硬體時間。Q 已知 x側/y8 或 y6 的條件分類只在本宣告二元 A/B 家族；即使 posterior 高也不是當前未查真值。PRE 永不冒答當前 world（UNKNOWN），Q 的 POST 用實收姿態分類，D 的 POST 仍 UNKNOWN。合法 Q 一次性更新在 paid macro 真 receipts 完整交付、POST 成功提交及 consume 之後；若中止不補票、不回填，partial 記錄分層。達標回饋是實到 (0,16,0)，不是未選路的真值。無錯探側的額外策略自由，避免把 VRD01 已處理的錯側混成 p 估計。

## efficacy roots、固定臂、條件反例

每根12返回 episodes（X,Y交替，i=0..11，X/Y各6）；每根內4臂各自真教學、真世界、同一預提交的外生 hidden schedule、同初始資訊與 Q/D 權利；root-level 配對，而非把臂、episode或solver step視為獨立效果樣本。固定八根（分配早於任何 seed；`p` 為 assessor-only true restoration rate，並不是 actor prior）：

| efficacy root | preferred | p_X | p_Y | trace shard |
|---:|:---:|---:|---:|---:|
|0|L|.70|.05|0|
|1|R|.70|.05|1|
|2|L|.05|.70|1|
|3|R|.05|.70|0|
|4|L|.70|.70|0|
|5|R|.70|.70|1|
|6|L|.05|.05|1|
|7|R|.05|.05|0|

Heterogeneous roots 0..3，兩鏡像組 (0,1) 和 (2,3)；homogeneous roots 4..7 是 null-cue 負控，不假定分拆一定較好。8 roots 有各自 domain-separated seed draw；同根各臂只共用相同外生 world sequence 不共用記憶或個體 state，沒有重抽、替換根、重選種子或看答案選平衡。實際 cue restoration 頻率可能偏離 p，無法保證發生足夠反例；如缺支持只記未驗，不重抽補足。policy mode 固定 C(0), P(1), Q(2), D(3)；每 shard root 順序遞增，每 root 臂順序0..3（非 actor feature）。

另兩個**條件對照** root8/9（shard0/1，各僅 C，兩者首選L、公開 horizon 3，cue X,Y,X；p_X .70/.05，p_Y同.05）。三次固定 u=.01,.95,.50，依 u<p 得共同第一 X 真 A、第二 Y 假 B，第三 X 真/假分歧。這兩根特意條件化，不隨機、不算 efficacy 結果或其兩個獨立樣本。所有 action 仍由同一 C DP 自己選，不強制 Q：前3次若未自然選 Q，對照失敗／未驗，不改策略。事前推導同模型前兩次 Q actual receipts 應 OPEN/BLOCKED，第三 X 已有一合法正票，仍選 Q；從全部教學、前兩次返回、第三 RESET/PRE/PROBE 到第三 Q 的第13個 COMMAND（global tick159：80+28+38+13）應完整 actor-visible bytes 相同（包含已付時間、命令與姿態），第13個 RECEIPT 首次真 y7 / 假 y6 分歧，宏 cutoff 第14步 y8/y6，POST 才分 OPEN/BLOCKED；求解後兩邊實際後續到達，不附送未選近路標籤。若前提不成立留原件，不重辦。

D 跨8 efficacy roots 每個返回 episode index 的完整 RESET..TERMINAL wire 應相同（相同 D 累積 tick、相同 public cue、同外左路；不要求鏡像教學源相同）。至少一個這樣的 index 要有實際 A/B 兩種真值支撐 censoring 負控，若 seeded 結果無對照支持，該項 UNKNOWN，整體不採策略。其他跨臂/根不把不同已付史錯當同史：同根四臂初始教學 bytes 應完全相同；所有同 policy/horizon/合法前綴一致的決策，其選擇一致；只比相同合法切點。本案根/臂數、種子及條件對照不可補算。

## 獨立 seed 承諾，凍結後才供唯讀 evaluator

在本預登公開後，獨立反方（數學 reviewer，非實作者）只生成一次 OS CSPRNG 32B seed，canonical seed file = 64 lower-case ASCII hexadecimal chars 加一個 LF（65B），不得重選。由 reviewer 記本預登精確 SHA 和 canonical file SHA256，只公開 commitment；此時不向實作者揭露 seed 或 episode outcomes，不讀 outcome 決定 p/orientation/order，不開 solver。另記 reviewer 何時產生 commitment 及一份不可覆寫保留原件。檔案路徑由主控在最終 code freeze 綁定固定 seed placeholder，實作者在封版前只需知既存 hash；沒有任意 caller 路徑或參數。seed 檔屬研究用 PRNG material，不是用戶密碼。封版後唯一 GO 才由 supervisor 以唯讀 O_RDONLY/O_NOFOLLOW FD 核 regular/uid/current owner0600/nlink1/65B、同 inode/name/hash exact；child evaluator 再核同 read-only FD 及 exact bytes，actor 不收 seed/path/FD/draw/hidden schedule。現有 process-local cooperative boundary，非惡意程式防逃逸。唯讀輸入原件獨立保留（目錄0700），記 size/allocated/hash，不占 7 個 output 檔之一，8KiB 保守納入128KiB allowance；若不符、未承諾或無法安全取到只 STOP。

唯一 efficacy schedule 規則（由允許的 evaluator 在 code freeze 後一次讀 seed，再凍結所有 8×12 hidden phases，不視臂重抽）：
- seed 是解 hex 後32B；對 efficacy r=0..7、i=0..11，取 SHA256 的精確 bytes：ASCII `VRD02-U-v1` + 一個 NUL byte + seed32 + root_id:u8 + episode_index:u8（皆 big-endian single byte）。
- d 為該 digest unsigned big-endian integer，M=2^256；cue X 若 i偶，Y 若 i奇。取表內 p_num=70或5；A iff d < floor(p_num*M/100)，否則 B。這是 domain-separated deterministic pseudorandom draws，概率至多1/M discretization，不稱獨立真實世界。生成一次 schedule 供全部臂，episode index 而不是臂實際花費 tick 驅動真值；固定 control u 不消耗 efficacy seed。
- actor/policy 禁讀 evaluator schedule 及未選 label；seed/actual schedule/hash 由 evaluator-only result 或另行原始 seed 揭露給獨立審查，封版後可重建但不可重跑。若實作者在封版前接觸真 schedule，審查 invalid，保留證據，不更換 seed。

## 共同強解析政策及前瞻取數

所有學習政策在教學結束時**相同 marginal Beta(1,1)**；C 兩個互不共用的 (a,b)（X/Y）；P 一個共用 (a,b)，即 pooled null-cue；教學不入計數。明示穩定、交換的 context-conditioned Bernoulli model 是 policy 假設；真實 p 固定為上表 .05/.70，故此不是已知生成器混合 prior 的 Bayes 最優斷言。C/P 的數學 DP 就是簡單強對照，在其假設內 exact；不稱新演算法，且不加入變點/時間衰老或其他策略。每完整合法 Q OPEN 只加 a 一票，BLOCKED 只加 b 一票；D 不加；同一 episode 不重投。actor 只以已收經驗及公共剩餘次數計算，不使用後續 observation 或隱藏率。

令 n 為含當前的公開剩餘機會數（C 取當前 cue 尚餘次數，P 取全部）。對 p=a/(a+b)，V_0=0、最小期望未來 paid ticks：
- D(n,a,b)=36+V_(n-1)(a,b)；
- Q(n,a,b)=p*(28+V_(n-1)(a+1,b))+(1-p)*(38+V_(n-1)(a,b+1))；
- V_n=min(D,Q)。Q 僅 Q<D；相等選 D。最終 n=1 時閾值 p>.2；有限 horizon 的探索選擇可不同，無免費資訊。
- C 兩 context prior 獨立且 additive costs，故在已知 cue 序列中每 context 可拆解單獨 n；P 同一計數器、全部剩餘 n。Q always probe、D always detour 不學 p/不做類別 posterior；但 route completion 同一已驗幾何、都不能選未觀測真路。
- 候選使用精確整數 numerator/common denominator S_n=(a+b)_n（rising factorial）；n>0 時 D_num=36*S_n+(a+b+n-1)*Vnum_(n-1)(a,b)，Q_num=(28a+38b)*(a+b+1)_(n-1)+a*Vnum_(n-1)(a+1,b)+b*Vnum_(n-1)(a,b+1)；取 min，Vnum_0=0,S_0=1。獨立 verifier 使用標準庫 Fraction 直接組上面期望值遞推（不調候選整數 helper），逐次核兩 action 值、tie、計數和 argmin。其餘 evaluator-only oracle 由舊獨立整數幾何從實際 prepose/action 求 postpose/velocity，不從 solver 本身回推。禁止以事後 unseen outcomes 模擬另一策略效果來判勝。
- a,b,n, exact denominator、D/Q numerators 及 action 在當前首次 paid command 以前寫 d precommit；a,b 及 decision 可由此前完整 actor wire 重建。C/P 同數值比較不混浮點、未見 truth 不得回流。固定 Q/D 用 (a,b,n,denom,Dnum,Qnum) 全0 sentinel，cue 與 action 真記；其實收樣本覆蓋另由 raw 重建。最大 a+b+n-1≤13，S_n≤13!, numerator≤38×12×13!，均 u64；n≤12，a,b≤13。靜態 bounded cache 不接 Runtime（最多這些有限 counts/horizon），無模型訓練。

## 仿真／科學 gate（事前固定，不重抽調參）

A. **工程收據：** 8 efficacy roots×4臂×12回程，另2 controls C×3＝390實際 returned episodes、34臂；四真教學/臂共136 episodes；526 mounts。32 efficacy arm pairs 不當32 roots。所有先驗 expected poses/velocity、真動作後 projection、全 bytes receipt、各次 Q/D cost/endpoint、最終全到達及原件完整；個體決策前 commitment、同根外生 schedule、4臂各自同教學 bytes、solver enter/return/attempt/valid/delivered counters、actual raw bytes 皆獨立驗等。無未付/後補/跨臂借票、Q錯誤標籤、D更新、重投、future packet 或 ID 洩漏。C/P 所有實際 x/y cue 的 action/cost/計數與獨立 Fraction 計算一致；同 lawfully observed state/horizon 選擇一致。缺任一硬證據/後果/bytes/資源、不符合控制項或 prefix，保留負例且 INVALID/INCOMPLETE 或對應 UNKNOWN；不調分也不重跑。有限 family 工程資格與政策收益判斷分開。

B. **真正歷史依存：** 同 preferred orientation、同 public cue、同剩餘 n 的 efficacy C，至少一個跨根可比較實際決策，在合法先前該 cue (a,b) 不同時真選 Q vs D（不是只換左右方向或 horizon）；所有相同 (a,b,cue,n) 的 C 選擇一致，所有真正相同 actor prefix/mode/horizon 選擇一致。記控制 pair 完整 prefix、首個不同真 receipt，及 D 的跨 root/cue index 同資料而 hidden truth 異 的負例。若 seed 使歷史依賴或 censoring 對照不存在，該證據 UNKNOWN，不以其他已知機制冒充。

C. **嚴格成本選取（僅 efficacy，n=8 根；更多資料不是更多獨立根）：** 每 root 每臂 T 含80真教學 ticks+所有12回程付費 ticks，不用只計成功。對照 P/alwaysQ/alwaysD 各以同根成對差 T_comparator-T_C；逐根、hetero subgroup、homo subgroup、overall 合計及最差根／負例均保留。同時分列實距L、blocked、Q/D選擇、每 cue 有效 OPEN/BLOCKED/UNKNOWN（D）、censoring coverage、p真值與子樣本 posterior（無效完整率不可宣告無偏），不以 episode/step 作 p-values。採用時所需的窄下一研究選取 gate 全部固定為：
1. 整體8根 `sum(T_C)<sum(T_P), sum(T_Q), sum(T_D)` **三項均嚴格**，異質4根亦三項均嚴格。
2. 每個異質鏡像根組 (0,1) 及 (2,3) 的成對總 ticks C<P 各嚴格，不能只靠一側/一 cue 排列。
3. 同率根4..7 中 C 相對 P 的額外費用逐根 ≤2 ticks（一次多錯 probe 相對 D 的自然付費代價），四根合計額外 ≤4 ticks；所有相對 P/Q/D 的實際負例及最差根仍完整報，不因門檻許容2而刪失敗。這個 pretruth harm rule 是研究判斷而非正式能力標準。
4. A、B 和所有上述成本 gate 必須同時成立才報「此固定小面板值得下一個**不同機制/真 consumer**的獨立研究」；任何一項失敗、UNKNOWN 或 tie 不採策略、不重抽、不改門檻、不展開更複雜 policy。精確同資訊 DP 本來就可追平其強 oracle，這不構成算法增益；Beta 模型未含真正的生成器 prior/世界變點，不作通用最佳結論。固定 seeded root panel n=8 不宣稱外部泛化或統計顯著，條件 controls 不計收益。不為追求合成高分重複 VRD01/R15/BP/codec 或虛擬人格加分。

## 原件格式與預算（待精確 code freeze，未實測）

只建兩個固定 trace shards，每 shard 四 efficacy roots + 一 control；無第三 trace、自動切新檔或壓縮失敗後重試。重用 VRD01 actor 公開 struct `>BHHBbbbB` 10B（type,tick,cost,cue,x,y,z,value，cue教學 A/B=1/2、返回 X/Y=3/4；action cardinal 1..4）。type RESET=1 PRE=2 PROBE=3 COMMAND=4 RECEIPT=5 POST=6 TERMINAL=7，預測 UNKNOWN/OPEN/BLOCKED=0/1/2，PROBE=0 直接 D 或首選側 cardinal 1/2。公開 wire 只有這些，不含 evaluator d/b 外層。b/c/r/e/d 的 binary tag 設為 ASCII；root/arm id 只 evaluator-only。所有 raw doubles exact big-endian IEEE bit pattern，不縮成只格點或字串，不丟失已選 action pre/post/velocity。每種 record 固定寬度，原件可機械解析及發現 partial 尾端：
- b=tag/root:u8/arm:u8=3B；每 arm-run 1。
- e=tag/root:u8/arm:u8/wire10B=13B；每教學 RESET 一；每返回 RESET/PRE/PROBE/POST/TERMINAL 五。
- d=tag/root:u8/arm:u8/cue:u8/a:u8/b:u8/n:u8/action:u8 (0 D / 1 Q) /denom:u64/Dnum:u64/Qnum:u64，共32B，每返回1；必須在實際第一 command 之前完整寫入，精確 u64 依前公式。
- c=tag/root:u8/arm:u8/wire10B/pre pose IEEE24B=37B；完整 c 提交才可能真 step。
- r=tag/root:u8/arm:u8/wire10B/actual post IEEE24B/actual velocity IEEE24B/expected grid xyz:3×i8/blocked:u8/ok:u8=66B。可投影且 mismatch 原 r 記 ok0不交付；更早 solver/body/static/projection failure 沒有偽 r，先在 current partial 保留可得 raw bits 與不可得理由。正確 r 才交 actor，命令已完整寫入、solver entered/returned、valid r、consume delivered五計數分開；實體 bytes與完整寫入 bytes分開，保留任何部分尾端。

Efficacy max 8×4×(80+12×38)=17,152 steps；controls max 2×(80+3×38)=388；**總17,540 max**，每 shard固定4根×4臂+1 control，各8,770 max。每步 pair 37+66=103B，**903,310B/shard**；每 shard b=17×3=51、e=(16×(4+12×5)+(4+3×5))=1,043×13=13,559、d=(16×12+3)=195×32=6,240，額外19,850B，總 **923,160B/shard < 1,048,576B**，每 shard 125,416B餘裕；二者上限1,846,320B。沒有額外 root/episode/record type；如需變更格式或最大數改版另審，不能事後放寬。不依賴壓縮率，actual cap 每次寫入前硬核、保留完整 c/r tier；所有原 physical raw 完整保留。result.json 不重抄逐步 wire：至多34 arm summary rows（每 row canonical≤1024B）+global/header/partial/error/schedule≤16,384B，總≤51,200B；實際 writer 再核65,536B上界。原 seed schedule 8×12 bits+controls6只在 evaluator metadata，可重建。任何 malformed/writer overflow/完整格式失敗即 INVALID_INCOMPLETE。

仍同 VRD01 **唯一一次全控制器90s上限、單CPU、8MiB量限**：最高87s GNU timeout，TERM後2s kill；父 monotonic child截止82s、capture cutoff84s、尾 receipt 85s內可供驗，不能借其他環境/重試。VRD01 3,704步8.05s 是估計 ~38s同 solver、不是此案的資源證明；時限到留 prefix，不以預測節省不驗實際。無編譯或模擬前置 run；預登/靜態審查不啟動世界。固定依賴 CPython3.12.2 -I -S -B、既有 NumPy2.1.3/Pydantic2.14.4/core2.50.5及原 helpers，原 manifest 核精確；同一既有9檔 genesis_lite import closure，只允明示 venv+conda 包路徑，不裝包、GPU、網路、共享主機設定、sudo/mount、DB、IPC、J2、Runtime、實庫或訓練。原 solver 與 source 原九檔、oracle.py/guard.py 等可重用來源依 `SOURCE_MANIFEST.json` 逐檔 exact；scene/step 及 launcher guard 改作僅此研究目錄的窄適配，原 VRD01 不修改；後續 code freeze 必須機械列出 complete manifest，兩反方及主控審查前不得 import/execute。

唯一 scratch 0700目錄內七固定 output regular 0600/O_EXCL/O_NOFOLLOW 文件：trace0.bin、trace1.bin 各1MiB正常界；result.json、stdout.bin、stderr.bin、launch.json、resource.json各正常≤65,536B。所有文件 RLIMIT_FSIZE 不可回升1MiB / RLIMIT_CORE0，單CPU affinity、4KiB block核實；7×1,048,576+131,072=7,471,104 <8,388,608。128KiB 保守 allowance 包括分配/目錄及上述唯一65B只讀外部 seed/所在獨占目錄之8KiB記帳；不宣稱 host-wide 或正式 A–C quota。trace0/1+result 的固定可寫 FD 和 bounded pipe 為唯一 child normal output；另種子 input FD唯讀，不能成 writer。父 capture pipe 65536B溢出 kill，固定文件簿核 uid/mode/inode/name/nlink/regular、apparent/st_blocks×512、exact final extent、resource 自身post-write審查與 exit；所有七檔及 seed原件保留到獨立收件，不能先刪再報通過。使用 VRD01 已驗的 process-local、unprivileged、fail-closed Landlock + Python audit guard，明示 ABI1 native truncate gap／受信既有 native deps／cooperative boundary，非 hermetic sandbox；若不可用、主機/檔案/資源前提不符或需新系統權限則 STOP，不放寬。只有主控在另個 exact code-freeze SHA/seed commitment 核後單次 GO 才能執行；本預登 0實驗、0種子生成、0新程式。

若需輸出可用 actor-only 資料，僅在收件後作 exact wire extraction 的固定投影（b/d標籤、seed、真值、raw未選不給個體；按每真 session 逐步合法 prefix），不先做衍生数据，不新增實驗。獨立審查逐步重建所有 cost/claims、每次 DP argmin、控制 full-prefix、同根 schedule、實際時間及bytes；主控另裁決。失敗、未知、未驗均保留；無任何 main merge 或正式架構變更。

當班 Dot（技術）→主控｜dot/i1-virtual-route-recurrence-02｜base 1b96a43ce67453e10aa59d083ce2996d7072ecdb｜唯一問題上述｜90s/1CPU/8MiB｜預登待獨立科學/數學審查，獨立 seed commitment 尚未建立｜0 code/import/step/run。此時不可執行。
