# WP-D／R5c 預登記 · 程序可見的 Linux CPU／RAM 預算快照

基準 `87f40a0`。[架構鎖 §§5.2、5.4、6](ARCHITECTURE_LOCK.md) 允許並行 WP-D 的探測／預算先行。[現有 MemoryManager](../genesis_lite/memory.py) 是軟額度：主機 RAM 及固定 cgroup 路徑的回報不能證明本程序的有效分層 CPU／RAM 限制。只比較**唯讀探測與保守解讀**；不修改 MemoryManager、既有調度、程序 affinity、cgroup 設定、OS、GPU 或模型；不分發預算或宣稱可以申領／保留所報資源。

## 唯一公開入口及範圍

- `python -B -m genesis_lite.resource_probe`：標準函式庫、一次、stdout 一筆去識別 JSON，不接受任意檔案路徑、不啟動工作負載。測試以注入式唯讀介面供應合成資料，不建立、加入或更改 OS cgroup。
- 只取本程序 `sched_getaffinity(0)` 的**數量**、`/proc/self/cgroup` 的統一 v2 成員、`/proc/self/mountinfo` 用於定位其 cgroup2 掛載、`/proc/meminfo` 的 `MemAvailable`。正確處理掛載欄位定義的轉義和路徑成分，成員映射明確時才從 leaf 讀到**可見掛載根**；不假設 `/sys/fs/cgroup` 一定對應實際 leaf。只讀各層 `cpu.max`、`memory.max` 及同層 `memory.current`；可讀 parent 的 kernel 匯總值，不瀏覽其他程序或子群組。歧義、越界、格式錯、缺欄／拒讀和不支援版本必須安全返回固定 reason，不猜某個可能的根路徑。
- 輸出只准：固定 schema/scope、各維狀態與固定 reason、affinity 數、可見 CPU 容量的**整數分子／分母**、proc 的 MemAvailable bytes、可見有限 RAM 剩餘與保守建議 bytes（數字、明確 `null` 或可解讀的限定狀態）。禁輸出 CPU ID、PID、工作／家目錄、cgroup 或 mount 路徑、主機名、帳號、環境變數、原檔文字或原始異常訊息。測試遞迴查輸出白名單。所有報告必標 `visible_only` 或等義固定狀態；即使可見根顯示 `/` 或 `max`，也不能斷言 namespace 外無限制。

## 預先固定的數值與拒絕準則

1. 合成可見分層，affinity=8、leaf CPU quota/period=1.5、parent=.75 ⇒ 有效可見 CPU 界 **3/4**；取 affinity 與每層已知有限比率之最小值，不將分數向上當作可用緒。另驗 affinity 比每層 quota 更緊、可見層都是 `max`。不累加父子，不把 CPU 時間當可用／空閒核數。
2. RAM 逐層計 `max(0, memory.max − 該層 memory.current)`，再取有限值最小；與 `MemAvailable` 取小只作當下保守建議值。leaf 限512用128 MiB、parent 限1,024用960 MiB、proc 可見2 GiB ⇒ **64 MiB**（不能把 leaf 用量代入 parent）。另驗 `current > max` 回報 **0 而不是未知**、proc 本身更緊、可見 max 不等同全機無限制。多檔依序讀不構成一致時點，其他程序的佔用可以變化。
3. 子掛載、帶合法轉義路徑、缺任一必要值、權限拒讀、v1／不能辨認之混合、歧義映射、混淆路徑前綴或越界。任何可能更緊而未讀的限制不得稱已完整；已見有限界可列 `partial`，完整建議應為未知／不作保證。一維失效不能捏造該維或掩蓋另一維可知項。不可見祖先常態均需標清。
4. **對照與判定：** 合成樹有明確列出的真值，驗每項數值、上下界語意與明拒；舊固定根的視角只作差異說明，不替換正式調度器。另在已授權本機及既有研究工作站各用同版公開入口一次；只驗 schema、匿名性、狀態／算術與資源，不要求不同設備或同一設備兩次的 RAM／quota 數字相同。不額外要求存取其他人程序、工作或配額；若任何環境或欄位不可讀，保留為 `partial`／未驗，不改主機以求成功。

每機限一個輕量探針、1 執行緒、**10s、128 MiB RSS、16 KiB stdout**；只保存匿名結果、來源版次、實測包覆成本、判據及拒答。定向測試僅用合成資料；不跑模型、不訪網、不進行 OOM／保留或壓力試驗。若錯把未知當無上限、錯算父層、泄露名稱或越過預算，本輪不通過並保留原工具；不得修改事前判據來配合實機。這不證跨程序資源仲裁、GPU/VRAM、交換空間、I/O、作業系統資源隔離或 R5 整體完成。
