# VRD01 · 程式封版與資源證明（待精確 SHA 獨立審查）

**CODE-FREEZE ONLY / 0 WORLD IMPORTS / 0 STEPS / 0 RUNS.** 精確預登 65d6f17f66af762a5f064c135a5074fd5a9a3a1c；事前審查澄清 b55351845af93a8ec8ca4dd10c739f48be7ca4d8。不得在核對前自行執行。僅有靜態原件/AST/launcher 語法核對，不含模型或實驗結果。main 與舊支線不動。不冒稱正式 P1、J2、A–C ENV、實物、人格或學習研究通過。

## 真實後果與分工

`probe.py` 只匯入既有9檔來源閉包，實際 actor body 只改合法 motion command、由 ReferencePhysics.step 產生下一個 World；完整 pose 位元留裁判、格點 pose 才投影給 actor。兩次作品建構沒有共享可變 World；每個 case/arm 的四教學及一次返回（160明示 episode mounts），返回中完全禁止 reset。每 paid command 先以完整寫妥的 c 列提交並送 actor consume，再做真 step、輸出 r 列，獨立判定 ok 才送回 actor；如已可投影及編成 r 列而 oracle/velocity mismatch，留 r ok=0 且 INVALID_INCOMPLETE；若在 step、取 body、靜態物件或投影等更早處失敗，不假稱有 r 列，不算已送達、不後補。失敗 receipt 的 `commands_committed` 只算完整寫妥的 c 列（不是必然進入 solver）；`solver_entered` 在實際 backend.step 呼叫之前即時計；`solver_returned` 在呼叫成功返回之後即時計；`valid_projections` 只算完整寫妥且 ok 的 r 列；`receipts_delivered` 只算 actor.consume 成功返回；`extra_records_committed` 及 `fully_written_record_bytes` 只算成功完整寫入的原件，若中途中止/部分寫入則實體檔可能有未完成尾端，父另測實際檔 bytes。通過必須五種步階相關計數全部相等 3704；不同 failure tier 不合併。每一步判定採 `oracle.py` 的整數矩形相交及格點阻擋推導，與世界實作的浮點 AABB/velocity/impulse 不共用程式，所有結果和路徑由實際 step 原件導出。沒有外部物理真值。在 known candidate family 上，未選的當前直路是否可到 y14 只留 scorer-only 模型推導，未當個人收到的資料。S 從實際本臂早史端點/已付真探查姿態列舉相容 A/B，錯探側不改成事後 C 版。真值 oracle 僅列無權上界。

`actor.py` 無世界/schema/solver/路徑/文件/環境/rng import；只有固定 struct。根/臂標籤與秘密 fixture 只在 evaluator-only b/c/r/e 外層，不入 actor wire。Actor policy 每臂固定入口（C、F_L/F_R、D），合法 cues A/B/A 與 episode reset, tick、已付 cost、實際 x/y/z、committed command/forecast。一筆10B的 big-endian packet = type:u8,tick:u16,cost:u16,cue:u8,x/y/z:i8,value:u8；每個新增 packet 就寫一筆 hex 原件，full-prefix 不反覆寫或偷偷從其他 arm 查。舊四 endpoint 在返回 reset 確認後清空，留下偏好側+B深度（兩個值，不報成實體2B或 RAM 最優）。C選動作後真移動，查詢即部分路徑；固定14 tick 的 probe 當下才給 postforecast，D probe NA、用完整 legal route 比對。回條貌似成功不能單靠 X/Y label；若獨立 oracle/mapping/步階錯誤，current partial 留 pre-command 及可得的原 post/velocity bits；返回後先個別擷取可序列化的兩組 raw bits，再核 body 身分、物件數、牆靜態及格點投影。未返回或 malformed field 用 null + raw_unavailable reason，絕不以假 pose 取代；current 是最近開始的 command，非每個 failure 必有新 response，不降低 gate。

Full byte equality：每個同臂的真/假早期與返回 prequery 整段全部 bytes 逐項比較；每個 late 真/假配對且有 probe 的 C、F_L、F_R 比較各自到第14 paid movement 的完整 wire（包括所有實際教學和初始切、選探查前承諾及探查回條），D 四組對照 full-wire equality。32臂教學跨臂相同 case 的 prefix 也必須 exact。此處是同程序 cooperative 設計隔離及可審查 call boundary，**不宣稱惡意 actor 防逃逸、正式通訊／資料庫，或已通過外部盲試**。左右確實藉真 pose 路徑鏡像；固定探查交換左右對照，不重跑另一臂當獨立根。所有計畫3,704步/最大3,776/矩形碰撞推導仍非實際結果。

## 唯一執行入口與限制

唯有主控核精確 freeze、同意一次新 runner launch 時，使用新工作樹中的絕對路徑：

```bash
bash /tmp/genesis-dot-i1-virtual-route-data-01/research/i1_virtual_route_data/run_probe.sh
```

不可直接啟動 probe 或改 launcher、參數、env、工作樹、deadline、序列或依賴，不准重試。launcher 先讀 manifest exact key sets；依逐檔 SHA 比對所有本次6程式及4份文件/清單（總10條 freeze manifest entries）與9個原生 Python source；FREEZE_MANIFEST.json 另由主控外部鎖整檔 SHA，避免自我雜湊循環。SOURCES 與 ENV_MANIFEST 在獨立提交機械生成，不手抄；原檔9個 expected set+每 hash exact64；env7個 metadata/interpreter expected set。父/子用既有精確二進位 `/home/es912/miniconda3/bin/python3.12 -I -S -B`，禁 site/.pth/user-site、bytecode，不借 mount/sudo/package/API key/GPU/network；子只明示工作樹、venv site 與 conda base site，verify exact actual project import origins/NumPy2.1.3/Pydantic2.14.4/core2.50.5 及 helper module metadata/origin。原包 `__init__` 空，不需 torch/psutil/Pillow，未啟動模型或訓練，未觸及 runtime/DB/IPC/J2。

**資源不放寬：** 試驗最高87秒的 GNU timeout 全控制器，TERM 後2s強制停止；內收據在啟動 monotonic 82s deadline 即 kill child，84s 捕獲 stop 邊界，尾端 receipt 必須 elapsed<85s 才可能供收件。準備 shell 僅固定路徑/參數/umask 檢查、exec timeout/time。PID 子與父同一 timeout process group（不 daemon），父設 affinity 為自己當時允許的第一顆CPU，child 繼承，實際確認1。父先設 RLIMIT_CORE=0、不可回升的 RLIMIT_FSIZE=1MiB，檢查4KiB block；唯一 child 只允許繼承兩個經 fstat/0600/uid/size0 核實的 regular trace/result FDs 及捕獲 stdout/stderr pipe，不寫其他路徑。父僅 `mkdtemp` 一個 unique 0700 scratch dir，O_EXCL/O_NOFOLLOW 建6檔（皆0600、不覆寫）：

|檔案|正常硬界|
|---|---:|
|trace.jsonl|1,048,576 bytes|
|result.json|65,536|
|stdout.bin / stderr.bin|各65,536|
|launch.json / resource.json|各65,536|

逐步兩記錄合計≤256B（command+receipt；靜態欄位長度上界以10B wire及3×8B原始double十六進位、最大座標/label位數計算可在234B內）、最多3,776 attempts；另外160 reset、32 begin、32 pre/32 probe/32 post/32 terminal =320額外記錄各≤256B。兩者極限總1,048,576B，程式計數/width/byte cap 皆 state gate。每臂完整 wire 約1kB in memory，不反覆寫至 scratch；aggregate ≤65,536B，overflow 只有 INVALID_INCOMPLETE receipt。父 stdout/stderr pipes 寫入 hard cap，溢出 kill，絕不留未界定 dump。六檔 OS RLIMIT 上界6,291,456B再加131,072B 4KiB分配與目錄保守 allowance <8MiB；正常寫入端更低。所有寫入是固定檔序列非 truncate/稀疏/預分配；不建立/刪除額外文件，不把 mount/host-wide spool/其他進程稱作限額。子 `guard.py` 在 native dependencies 前只做不需 root 的 **fail-closed Landlock**：基於 [Linux kernel API](https://docs.kernel.org/userspace-api/landlock.html) 與 [x86_64 syscall table](https://github.com/torvalds/linux/blob/master/arch/x86/entry/syscalls/syscall_64.tbl)，process-local no_new_privs，再令 EXECUTE/WRITE_FILE/REMOVE/MAKE 全 denied（ABI2加 REFER、ABI3加 TRUNCATE），無 allow rules；已有父開好的 FDs 依文件仍可寫。現行主機檔案/sysfs 唯讀資料為5.15.0-139-generic x86_64、CONFIG_SECURITY_LANDLOCK=y、active list 有 landlock；**未實際探 ABI**。在唯一 run 若不支援、prctl或 ruleset enforcement 失敗 STOP 保留 receipt；ABI1 若無 TRUNCATE，仍保留已知 C-level truncate 未受 Landlock 完整限制的 caveat，已知現有 trusted dependencies 及固定合作 writer 無任意 truncate 路徑；Python audit hook 同時封鎖 write-open / truncate / mkdir/remove/rename/exec/fork/subprocess/socket。不是 hermetic sandbox，不主張 ABI1 可阻擋所有任意 native syscalls 或正式 A–C 宿主全輸出 quota；不為此改主機或權限。HOME/TMPDIR/cache 均指向 own scratch，任何未預期檔案或 resource proof 不符 INVALID_INCOMPLETE，停止。

父的正常 file set / stat identity(ino/dev/uid/mode/nlink/regular file)與 actual allocated(st_blocks×512)及 apparent(size)分列；resource 最後寫入前核空檔身分/normal cap 和總量 allowance，寫後重新核六檔同一名稱的 exact stat identity、權屬、0600、regular、nlink=1、各 normal cap 及 exact 最終 extent（resource 自身 bytes 亦與已編碼 receipt 長度比對；另五檔 extent 不得改變）。resource 內容只記錄其自身寫前檢查及 final_resource_self_audit_pending，不能自含寫後 hash；最後 OUTER_STATUS 與 exit 包含上述自身/全檔檢查，若 final audit 不符一律 INVALID_INCOMPLETE/exit1，即使 receipt 內尚為待獨立核對的候選。receipt 有 child reaped、per-file SHA/bytes/allocated、stdout/err cap、wall、RSS、CPU sys/user。父監督、資源出錯或 outer timeout 不代表任一 probe 合格；若 outer kill 早於 resource receipt，保留有限已寫 prefix / initial receipt 及工具 outer exit/time，記 INVALID_INCOMPLETE；不自動重試。所有本次6檔**保留在私有目錄不刪除**直到主控獨立核收據，非事後清除換取過 gate；child 必須已 reaped、無顯示額外 scratch 成果。若需要移除本次 scratch 只在證據另行保存且依工具授權精確處置自有目錄，不在本次執行清除。執行本身不寫工作樹、不上傳，不修改任何原 world 資源。只有確認加 receipt、完整原件與客觀 gate 判決後另分段公開成果；無任何 real measured evidence before launch。
