# WP-D／R5d · 兩台主機可對應本程序的 v1 控制器，均未見有限父層

**裁決：兩台都確認了本程序在 v1 階層中的位置，兩台都沒有讀到有限的 CPU 或 RAM cap。** 有限父層的真機正例是 **0/2**；作業系統有沒有執行某個有限額度**未測**，不是測了兩次失敗。探針只讀、不發放資源，不更動 [R5c](R5C_RESULTS.md)、MemoryManager、排程、主機、CUDA 或模型。

[事前協議](R5D_PROTOCOL.md) `bbe6382`，SHA-256 `bc82319c3db0e2ef011fba9ffa4855b5ab408d163cef48d43fb8d4e8e2753553`；[新入口](../genesis_lite/resource_probe_v1.py) `python -B -m genesis_lite.resource_probe_v1`，SHA-256 `f9742e1967e9aec69593bcc23b8eb98daaf7a91c6a718343f86340094b16d73d`。兩機分別在自有私人目錄、未設定 affinity 的單緒標準庫程序正式執行一次。第二機使用既有無 pip 的隔離 Python；收到三份程式及協議，沒有第一機的觀測值。各自主機來源前後核對，從封存件重建了外部計時收據，未重採樣。

|程序可見的值|第一機｜Python 3.12.2|第二機｜Python 3.8.10|
|---|---:|---:|
|v1 CPU／RAM 映射層數|2／4|1／4|
|兩維的狀態與原因|`observed / no_finite_visible_limit`|同左|
|有限層／有限祖先（CPU 與 RAM 各自）|0／0|0／0|
|affinity 數；可見名目 CPU 界|12；12/1|8；8/1|
|proc 當時 MemAvailable（B）|24,050,352,128|31,316,332,544|
|RAM 可見硬 cap／模糊餘量／可調度建議|皆 null|皆 null|
|外部牆鐘／峰值 RSS／標準輸出|0.05 s／13,388 KiB／517 B|0.02 s／11,612 KiB／515 B|

[第一機匿名原件](results_reuse/r5d_local.json)與[資源收據](results_reuse/r5d_local_metrics.json)；[第二機原件](results_reuse/r5d_workstation.json)與[資源收據](results_reuse/r5d_workstation_metrics.json)。兩次 exit 0、stderr 空，均低於 10 s／128 MiB RSS／16 KiB stdout，兩原件 SHA-256 分別為 `232c49576bc00d209d98b404df4e9afe7517a18598977db5f66d43e87516e5f8`、`611cf4386bdb00cfae772a31eaf6bc39677ff21b8b19a585fb04251e29113a70`。

## 合成正例、實機界線與下一步

[50 項新控制](../tests/test_resource_probe_v1.py) 加 42 項 R5c 鄰近回歸，共 **92 項通過**。在具有明示真值的合成階層中，葉 CPU 1.5、父 .75、affinity 8 應得 3/4；RAM 葉 512−128 MiB、父 1,024−960 MiB 得可見硬 cap 512 MiB、模糊餘量 64 MiB。亦驗可見全不設有限額、僅該層無限制的標記與鄰近真有限值、0 與未知、分層未啟用／缺檔、遮蔽／拒讀、不同控制器分離及匿名性。這個有限正例來自 fixture，不是上述任何一台實機的配額。

Gemini AGY 依匿名兩機數字提出命名空間、競爭與時間點的限制。三名 Dot 對照原件與公開入口後，**不採納將主機本身稱為無限制、或把 0/2 當成硬限額執行失敗**。新增證據是兩台先前在 R5c 無法明確映射的 v1 控制器，現在都能列出本程序的可見層級；未看到有限 cap 不等於看遍所有上級，也不代表系統必將這些 CPU 或 RAM 交給此程序。v1 用量即使可讀也可能有誤差，依序讀檔不是原子快照。本輪完全沒有採用其他程序的資料、製造超載、觸發 OOM 或改 cgroup。

保留原 v2 工具與調度。進一步驗證有限父層，需另外取得**現有、獲授權且能獨立核對的有限配置**；不為累積樣本重跑這兩個未見有限額的環境，更不為此調整共享 OS。跨程序仲裁、強制隔離、純 v2 實機有限正例、部署與 R5 整體仍未驗收。
