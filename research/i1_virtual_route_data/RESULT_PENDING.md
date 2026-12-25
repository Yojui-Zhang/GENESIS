# VRD01 · 單次虛擬資料產生實測原件（待獨立收件）

**RUN_RC0_PENDING_INDEPENDENT_RECEIPT_AUDIT / NO ADOPTION / NO RETRY.** 唯一核准封版 ad3f3bb7538bca8740a325f76f3e99606c494c70；manifest f1f441a6f1ef09838f774ecf27407ca4c8b411bef81e4327c77a10fe44409eba。本次確有一次既存 ReferencePhysics 世界資料產生執行；以下先呈原始子程序回條及資源監督結果，不能以自評 PASS 替代獨立原件重建。

## 原件與守則

- 8 deterministic fixtures / 4 matched truth pairs / 4 arms = 32 arm-runs（四教學與一返回，共160 episode mounts）。重複教學歷史與配對/臂不算獨立人類或學習樣本。
- 未改 main、正式 source、架構／HOLD，未進行模型訓練、資料庫、P1 A–C、IPC、J2、實物或資料下載；已付 command 由現有虛擬 solver 生成 pose/velocity 後再投影為個體可見資料。
- `receipts/` 六個檔皆為原始合成世界輸出與同一次 resource/launch receipt，逐 byte 保留，不含主機私有路徑或憑證；stdout/stderr 實際均零位元組。`RECEIPT_MANIFEST.json` 記每檔原始 SHA256、實體及 apparent bytes，外層工具 exit/time/extent 和一次性執行次數。原私有 scratch 六檔保持不刪，不藉清理過 gate。
- 子回條 self-status PASS_VIRTUAL_DATA_ENGINEERING_ONLY；外部狀態仍為 RUN_RC0_PENDING_INDEPENDENT_RECEIPT_AUDIT。

## 原始機械回條與實際費用

指令完整寫入、solver 實際進入、成功返回、有效 projection、消費交付五計數為 (3704, 3704, 3704, 3704, 3704)；另 320 完整其他事件。原 trace 7,728 行（c=3704、r=3704、e=288、b=32），原件 868756 B。子回條列32/32個體到達本次終點，不代表一般導航或認知能力通過。

|arm|臂次|教學 command ticks|教學實際距離 L|教學阻擋|返回 ticks|返回實際距離 L|返回阻擋|返回預測 U/O/B|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|C|8|640|464.0|176|276|272.0|4|4/2/2|
|F_L|8|640|464.0|176|290|280.0|10|6/1/1|
|F_R|8|640|464.0|176|290|280.0|10|6/1/1|
|D|8|640|464.0|176|288|288.0|0|8/0/0|

全臂教學合計 2,560 ticks、返回 1,144 ticks，總 3,704 command ticks；實際走過 (1,856+1,120)=2,976 L，另 728 阻擋嘗試各按一 tick 付費。L=1/32 m，tick=1/32 s 皆是模擬尺度，不是電力、焦耳或真實時間。C 返回總 276 ticks (均34.5)，固定左右各290 (均36.25)，D直接繞行288 (均36)。包含各臂實際教學80 ticks/根後總為916/930/930/928，各臂相同比較資訊。

原始返回 C near 真/假 28/38 ticks、late 真/假皆36（左右鏡像）。Near false 先兩次阻擋仍付費，因此 C 最壞38 大於 D=36，不能只看平均。所有32臂 pre UNKNOWN。C在宣告候選 family 內 near真2 OPEN、near假2 BLOCKED，late4 UNKNOWN；不把不見的當前直路或未選 action 當成已收據。S（同資訊、對自己實際選側/已付 probe 後姿態作解析相容判定）與各臂決策同結果，沒有任何對強基線的優越性；限制固定14-tick macro，未測提前停止、更晚探查及其它合法 route 可能較佳。

子回條宣告 byte equality gates：{"D_pair_full":4,"early_across_arms":24,"late_pair_cutoff":6,"late_truth_unknown":8,"mirror":12,"truth_pair_early":16,"truth_pair_prequery":16}。獨立個體與機械原件審查仍須從原 trace 重組 full wire、最早/最晚 cutoffs、距離和成本，不用單靠子回條的 gate counts。

## 實際資源與隔離界限

外層一次退出0，8.05 秒（峰值47,108 KiB RSS）；父 controller 8.000588480033912 秒；child user/system 7.857904/0.059984 秒；1 CPU (CPU0)。無 timeout/pipe overflow，child reaped，最後 resource 及全部檔案 identity/normal cap checks true。實際含目錄 apparent 891,478 B / allocated 905,216 B，遠低於 8 MiB；非正式 A–C host-wide quota 授權。Landlock 實際 ABI1，mask8179，Python write audit guard 生效；ABI1 無 truncate_right 不主張任意 native syscall hermetic。正常限定 writer/6固定FD及文件上限，保留此既知限制。

## 目前結論（待獨立審查裁決）

原件看來支持狹義的資料產生工程：在固定既存 solver/宣告 family 內，實際所選行動可生成具可重建的模擬私有感知回條，有同史 ambiguity、錯探代價、以及有證據才切換/否則 UNKNOWN 的基本資料類型。此不是人類記憶信念資料，不是自主學習、因果認知、人格、First Mind、First Genesis、外部校準或泛化的證據。最早預登為資料源工程，仍不得以合成試驗成功提升正式完成度；不得藉本次取數資格自行開啟實庫/J2或解除 HOLD。獨立 receipt audit 與主控裁判結論將另記，原件不重跑。
