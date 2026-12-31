# GENESIS Embodied Individual Preview v0.3
## 持續工作與個體記憶 / Persistent Task & Personal Memory
這是 Linux x86-64 的離線原生研究預覽，與先前 Individual Research Preview v0.3 為不同系列。使用真實的有界 Carry 世界、局部視野、身體、行動時間及成本、可移動的物件、本人取得的位置記憶。個體能保留一項由使用者授予的工作，透過其最初取物位置記憶恢復工作。這是可操作的限定研究能力，不是自然語言智慧或完整自主意識；目前世界不會在程式關閉時繼續流動、不是大型社會或成熟虛擬實境。沒有雲端模型呼叫、不需 GPU。不會自動升級既有個體檔。

### 第一次啟動
解壓縮後進入封裝目錄。在 Linux 終端機：
```sh
STATE=$(mktemp -d "$HOME/genesis-task.XXXXXXXX")
./START.sh "$STATE"
```
一次輸入一條指令。
```text
new
inspect
observe
explore
activity
assign
run
inspect
memory
run
run
activity
pause
save
quit
```
探索可能自然失敗、耗盡時間；只有在合法探索完成時 assign 才能接受。run 每次會前進一個有界活動段，正常三次真實搬移後可在恢復階段暫停；以 activity 和 inspect 的實際輸出為準，不要把尚未完成的放置視為完成。程式不會在沒有 assign 時代替使用者授權。個體自己保存的是已付費的真實行為，不是文字故事或先知答案。

### 續接同一個體
保留同一個 STATE 目錄；新開終端時可直接傳入先前建立的絕對目錄：
```sh
./START.sh "$STATE"
```
```text
open
inspect
activity
memory
why
resume
inspect
activity
pause
save
quit
```
視目前活動狀態繼續 run 或 resume。不要再次 assign：已經授予的工作不需重發。完成後再次 run 不應新增付費操作。save 僅在已提交、手上無未完成物件且原生狀態允許的邊界接受；若被拒絕，依回傳狀態繼續或停止，不可清掉手中物件來假裝成功。個體保存在該目錄的 individual.gpv3 與身份檔 .genesis-identity；請作為一組保存。不可把另一個身份的檔案混入此目錄。每次新建使用獨立空目錄。

### 指令含義
- new：建立新的空白研究個體與世界。
- inspect / observe：實際身份、局部視野、身體及剩餘步數。
- explore：有界探索，不授予工作。
- assign：唯一固定暫時移動與歸位工作。
- activity / memory / why：顯示實際工作、自己觀察／操作的歷史與可證實理由；不支付世界行動成本。
- run / resume：執行下一活動段；resume 從保存的活動恢復，不重新指導。
- pause / save / open / quit：穩定暫停、保存、恢復及退出。僅支援原生證實可保存的合法狀態，不承諾瞬間斷電原地恢復。
- UNKNOWN / BLOCKED / INCOMPLETE 是真實限制，而不是完成。物理資源及 128 步有限；不是千年加速世界。

### Rebuild
Distributed native ELF is the exact binary used in the release smoke. Source layout is included under research/i1_first_mind. To build an independent copy using GCC/G++ with C++17, run from the package root:
```sh
./research/i1_first_mind/embodied_preview_03/BUILD.sh ./genesis_embodied_rebuilt
```
Never replace your existing saved individual or previously distributed version without backup. See RELEASE_REPORT.md and MANIFEST.sha256 for tested scope and content integrity. No test seeds, world answers, raw research states or private original individual are distributed.
