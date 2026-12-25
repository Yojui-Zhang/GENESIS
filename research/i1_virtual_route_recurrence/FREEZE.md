# VRD02 · 靜態封版（待獨立審查，一次性執行未授權）

**CODE-FREEZE ONLY / 0 SEED READS / 0 SCHEDULE DRAWS / 0 WORLD IMPORTS / 0 STEPS / 0 RUNS.** exact prereg a2f11c28695754e67c47409d3172c394929b5365；獨立 reviewer seed commitment 綁得實際 2026-12-25T17:11:04.137734+00:00、SHA256 a6494cd14bc0986a491fdd35ca39733f96a14a8cc1cc67791e45658f06015f1b（canonical65B），實作者未讀到 seed；無 outcome。事前科學、數學獨立反審已准許封版；目前未執行任何研究程式，無原件或成本結果。只能在主控核 exact freeze/sources/environment/seed 狀態，兩道獨立新程式反審 CLEAR 且 MAIN ROOT GO 後單次執行。main、舊 VRD01、正式架構及 HOLD 不動。

## 窄實作／獨立驗證

- `policy.py` 不 import evaluator、seed、world、oracle、files 或 RNG；Actor 只收 policy mode、公有 horizon 及原 10B packet。四實際教學不投 p；X/Y cue 3/4；相同 marginal Beta(1,1)；C 分計數、P 合計數、Q/D 固定。Q在 full paid probe、獨立真 receipt valid、POST 寫入且送達後單票更新；D UNKNOWN、不投。PRE 永為當前未查 UNKNOWN，選 Q/D 是期望付費決策而非先驗指認真 A/B。每真 episode RESET 只在預先宣告邊界，返回不重置；command/receipt/terminal state checks。同一純數學 memoized integer recurrence 以 (n,a,b) 為 key，沒有 actor/seed/outcome metadata，跨臂 cache 不存私史、不主張實際計算速度優越。
- `verify_dp.py` 使用獨立精確 Fraction recursion 核兩值、分母、argmin 及 tie D，不讀 policy helper；`probe.py` evaluator 另按已合法送達 POST 重建 C/P posterior 計數及 n；d32B 在 actor 作決策後、PROBE及第一次真 movement前完整提交 exact a,b,n,action,den,Dnum,Qnum。兩政策的重建及候選都不能讀真 schedule；本模型 Beta DP 並非真生成器 two-point prior 的最佳策略。Q/D d 欄除了 public cue/action全0，不虛構 posterior。
- `probe.py` evaluator 唯讀一次 seed FD、核 canonical65B/hash/身份後關閉 FD，再一次依原 prereg SHA256 domain-separated 規則組 8 efficacy schedules，及2固定條件對照；同一外生 episode sequence給同根各獨立 arm reset，actor interface 不含 seed/真假/序號/臂根 label 或 outcome schedule。前後 supervisor 驗 seed custody file hash/name/inode/uid/mode/nlink/RO/extent、所在0700獨占 dir，keeper 文件全程唯讀；子核 seed 後在 actor/native dependencies 匯入前關閉 seed fd。這是 cooperative separation，非惡意程式 hermetic。
- 直接復用 frozen VRD01 `oracle.py` 的整數格點 step 和 plan/infer、原 `guard.py`；原9 project source 不改，near geometry scene/step 是舊 runner 的窄重用（depth固定8）。實際 ReferencePhysics 只由 actuator motion target 推進、所有 raw actual pre/post/vel bits 不縮投影；教學與回程實距沿 VRD01 邊界核 TOL 而保留實際數值，不用期望值代換；每次獨立整數期望/浮點誤差門檻原 TOL=1e-10m 或 m/s、每步靜態牆核對。先寫完整 c37B、再 solver entered/returned、可得 raw fields 在 static checks之前存 current；完整 r66B ok才送 actor；失敗若在更早階段未有 r就如實留前綴/actual partial與不可得理由，不合併 counters。actual path distance/ticks/blocked 分報，非焦耳。
- `research` 逐 shard 固定特定4根×4臂+1 C control；同根跨臂完整教學 wire equality；D逐 episode index完整返回 suffix across全部8根、實際相異 A/B truth support。C/P 每下一步由其 actual receipts 重算，full same visible prefix/mode/horizon 必選完全相同決策；C同(a,b,cue,n)選擇一致，異質經驗 witness 需同 orientation/cue/n真 Q vs D；控制 root8/9 首兩回真選 Q/Q，共同 prefix 第三 Q receipt159前全部bytes相同，第一差 receipt159 y7/y6；若 seed/控制無充分支持，保留 gate false/UNKNOWN，決不迫選/換種/no retry。32 efficacy arm-runs 僅八根，兩 control 不列效益。所有 root-level paired cost、homogeneous loss上界、hetero/mirror/overall 嚴格門檻按 prereg，無調整。子 report status COMPLETE_VRD02_ENGINEERING_RECORD 只表完整計算/原件，任何 efficacy gate 不符 selection=NO_ADOPTION，不是策略通過；即使全部候選 gate 成立仍只建議不同機制獨立研究，主控另裁決。
- 原先 VRD01 已驗工程（非學習）資料不輸入 actor 來充當訓練或 classifier：只有相同已知 geometry/cost interface 和本案真 teach/return 行為。無正式 Runtime/DB/IPC/J2／實庫／訓練或新依賴。

## 資源與完整原件

`integrity.py` 以 exact key sets、逐路徑 canonical resolve 和 sha256 核 freeze10、project9、reference10；freeze manifest 自身 SHA 由主控外部鎖。ENV 使用舊不可變 ENV_MANIFEST 七 metadata/interpreter hashes 與 runtime 實際 project9 import origins 及 version/module來源。只使用固定舊 Python3.12.2 -I -S -B、明示既有 venv/base site，沒有新安裝、torch、user/site hooks、pycache。seed placeholder 已在 launcher/integrity 固定成唯一 read-only custody path；不作任意 path arg，直到正式 GO 才讀。commitment file本身亦在 freeze manifest固定。這不是「完整環境與 native deps 所有binary」的 hash保全，而是舊已驗狹義閉包、metadata、origin。

唯一精確 launcher（待 GO，現在不得執行）：
```bash
bash /tmp/genesis-dot-i1-virtual-route-recurrence-02/research/i1_virtual_route_recurrence/run_probe.sh
```

包裝器87s GNU timeout、TERM+2s，單CPU、原 child deadline82s/capture84s/eligible elapsed<85s；全控制器90s邊界，未實測。上一輪 VRD01 8.05s 只供估計，不承諾本案能在期限內達標。父 supervisor RLIMIT_CORE0/RLIMIT_FSIZE不可回升1MiB、4KiB block條件；1私有0700 scratch、7固定 O_EXCL/O_NOFOLLOW 0600 outputs，trace0/trace1各1MiB正常界、result/stdout/stderr/launch/resource各≤65,536B。7×1MiB+128KiB <8MiB；seed 65B唯讀input及獨占dir實際存在於 output scratch外，需 separately stat 且 apparent/allocated均≤8192B，含於128KiB allowance，final也分別加總。不宣稱正式 A–C host-wide quota；本輪正常 writer path 只有三個 child 可寫固定 FD（trace0/1/result）及兩 pipe，seed extra FD read-only 且 actor import前關閉。成功/失敗都保留原七檔。偵測stdout/stderr overflow立即 kill；任何 prelaunch/seed/import/超時或資料條件不成立，留 INVALID_INCOMPLETE 及部分已寫原件、一律不得重試。父 cap/extent/identity/nlink/uid/mode/name/sha及 resource 自己寫後完整 final audit、seed後驗，outer status和exit都要符合，若未留 final receipt則如實記未知 resource，不猜通過。

`Trace` 固定每 shard b17×3、e1043×13、d195×32，max 8770 c/r pair ×103，加總 **923160B/shard**（額外19,850）。每筆獨立 fixed width，**全部 big-endian**，c37/r66/e13/d32/b3，原 IEEE24B pre/post/vel，一步 max103B，所有 actual 完整或 partial 都保留、不壓縮。實際每 shard prefix 的 fixed complete byte counter與 physical extent 分開；full result校驗所有五步階計數實際相等、actual bytes=103×實步+19,850。report至多34 row、每 canonical ≤1024B，header ≤16384B；writer ≤65536B，否則保留 bounded partial invalid；無重寫 trace、重抄 wire至 result。個體 full prefix 比較在本程序有限 memory，不另外寫 scratch，不主張 RSS固定。

先固定 seed/hash/manifest 再 guard ，child只在既有 trusted dependencies 匯入前原 unprivileged Landlock empty ruleset + Python audit hook；deny新寫入/execute/socket/fork等，ABI1缺native truncate right且寫前FD仍可寫；此為 cooperative file budget，不等同任意native code sandbox。seed只讀；未授權額外counter／工具/host權限不使用。只有實際完整收據、獨立審查及新的主控裁決才能發布研究結果或actor-only衍生，非本次封版。無主線/備份改動。
