# WP-D／R5f 預登記 · 個體的工作記憶、可回播歷史、與實際領用額度

依 [AL-1.3 §§5.2、5.4、5.6–5.7、9.3](ARCHITECTURE_LOCK.md)、[研發計畫 R5](../PROJECT_PLAN.md) 與 [G5 記憶估算](COGNITION.md)。基準 `c51fe7c`。**本輪是隔離、可分別否證的 3 項量測，不改記憶模型、不接正式世界或排程器。** 僅用自行生成的中性合成資料；不接受外部狀態、模型、歷史或權重。不開啟原 R4 留出。不把封包接上世界，不從全域稽核資料向個體灌入他人記憶。

## ① 實際製造與讀取 C3 封包：0／1／100／1,000／10,000 筆

- 每個 N 在獨立新 Python exec 程序、同版本、同暖身、只用 CPU，實際呼叫原 `genesis_lite.world.recall_binding.capture` 建立 N 個不同個體的 Packet 與另持的可信收據，並以獨立 expected contexts 呼叫原 `verified_batch`。不得以廣播一列、同一 payload 參照重複 N 次、乘常數或 10,000 個 live world 物件代替。固定 ID i=1..N、branch/generation=1、revision=i、acquired/available/query_tick=1/2/3；FP32 歷史 4×17，第 t=0..3 筆 j=0..15 值為 i+t/8+j/128，最後一維按 i+t 奇偶取 +1／−1（偶正）。cue[j]=−i+j/32。索引、大小、形狀、實際元素、每列歷史及 cue 按獨立公式逐值、逐 FP32 位元相同。記不同來源 payload/identity 的筆數；N=0 的空批回傳 None。
- 既有「272 B × 10,000 ≈ 2.59 MiB」只算私有 history。逐件實量 payload=272+64=336 B、Context.header 的 7×u64=56 B、另持收據32 B，**等價邏輯輸入 424N B**；成功批次的兩個輸出張量邏輯元素總長=336×實際通過列數，空批為0。兩個連續批張量即可，不要求每個體另外兩個 tensor；header 是編碼長度，不假稱常駐已留56 B。報每一 N 相同暖身後、捕獲後、批次回傳仍持有時的當前程序 RSS 與歷史峰（Linux VmRSS／ru_maxrss）及時間；分開原始值、N=0與各自基線。不能從差額除 N 認定個體獨占 RAM，不能將邏輯 bytes、峰 RSS、VRAM 或工作區相加。
- 接口控制另用非正式小夾具：相同 payload 不同擁有者／分支，混批合法／不匹配的 expected identity/revision/time 或外部收據時只出合法索引、全拒回 None、不等長序列明拒。這是已登記資料的綁定／時序與序列化功能，不主張防重播、資料原始真實性、授權系統或認知品質。

## ② 真 Runtime／SQLite：32 筆不是 byte 上限，不等於遺忘全部歷史

- 四個間隔不接觸、靜態 `dynamic=False` 的既有簡單物件：目標及另一有獨立初始標記的主動者（idle，memory_budget=32）、另兩被動者 `agent=None`；以真 `Runtime.load_data` 載入為初始世界，不製造初始化事件。原物件上限 2,048 不上調。原 reference physics（articulated-v1）、CPU、固定設定 checkpoint_interval=8、max_ticks ≥40；不引入外部 RNG/專家。僅對 `Runtime.event` 使用確定性、中性的獨立情緒測試替身，不測情緒或自主行為。被動物件無 AgentState，不等於沒有世界狀態或不佔空間。
- 事先固定 2 個獨立文字條件：目標在每個新 tick 收到一則等長 ASCII 固定寬度前綴（路徑標記取相同長度、兩位 tick）＋128 個 `a` 或 128 個 `茶`。同碼點數，不是同 UTF‑8 bytes 或 tokens。主線 tick 1…40，真 prefix bookmark 在24，主線40保存並回到該 bookmark，另建不同標記的25…40至40。明確保存 `prefix24`、`main40`、`alt40` 三個真 bookmark。另一主動者及被動者不接收。每個文字條件**兩條各40筆，共56個唯一事件（24共同、16+16）**；末32筆是同支9…40。比較 0/4/8/24/32/33/40 的可見目標字符串、序、分支與各物件身份；被動仍無 agent，另一主動記憶完全不變。事件1…8由兩支過往tick8可取回，不在tick40的工作窗；未到前綴不包含未來或另一支經驗。只測這一條 append/FIFO 路徑，不推論任意載入狀態都有32上限。
- 真 `Runtime.save(.sqlite)`、`read_journal`、新 Runtime 的 `load_data`：分別從原有持久 keyframes 及**副本去除所有持久 keyframes**的 `initial + events + 完整 branch/head/tick + backend/options` 還原；兩種方法與 live 狀態比，都要核根、56個不可變事件 ID/parent/tick/patch/cause、兩個分支頭與序、指定見證時間的完整世界值及正確私有窗。去持久快照的重播仍可在程序內生成新快照；稽核歷史不等於目標可讀全部歷史。缺一個仍被引用的必要祖先之隔離副本需明拒；目標不被覆寫。空白事件、錯誤物件與拒絕前後的局部狀態另核。程式若產生不符事前事件數或身份，報失敗，不刪掉事件使數字相符。
- 相同前綴長度下，兩文字條件在任一支完整32筆的目標純字串 UTF‑8 bytes 應差 **8,192 B**；逐項報 code points／UTF‑8 bytes、窗口及56事件的字串邏輯量、序列化整個 patch/metadata/cursor/keyframes 的 bytes（SQLite 用 `length(cast(payload as blob))` 或等價原位元測量）、SQLite 檔/存在時 WAL / SHM、程序RSS分帳。SQLite 保存完整 upsert、快照及索引；同一事實可存在數處，不把這些量誤加為唯一記憶，亦不把記憶清單截尾當作刪除因果。

## ③ 原生 Resources 只做隔離整包額度：拒絕必保住證據

1. 對②每個完整的文字條件，由可信研究生產端以原 `journal.dumps`（UTF‑8、排序、緊湊、非 ASCII 不轉義）將 `Timeline.dump()` 的持久 `keyframes` 換為空列表，其餘 v8 因果欄位不變：initial/root、物理 backend/options、region_size、各唯一事件一次、branch heads/ticks、當前 cursor。**C_FRAME = 8-byte 小端無號正文長度 + 正文 + 32-byte SHA-256 正文校對值**；此 32 B 是只對正文原始位元的 SHA-256；生產端另持完整 C_FRAME 和 O_FRAME 的外部預期 SHA-256。在允許讀取後才驗長度／內容，包內自報不算獨立身份認證。C 為整個 frame 的實際檔案長度，僅此表示、這段有界的必要提交包，不是所有編碼的理論最小量。O_FRAME 是當前完整世界 `journal.dumps(world.model_dump(mode='json')).encode('utf-8')`，O 為實際長度。它是**獨立研究選用的整份快取**，從 C 重新算出後須逐位元相同，不是原 SQLite 自己產生的 keyframes。C/O 不等於第一層封包或張量。僅有合成私有檔、額度內實際位元；來源檔、可信預期、Python/SQLite 狀態與索引另計，不聲稱整個程序被限額。
2. 只在研究 helper 使用現有 [execution::Resources／Scope](../native/runtime/execution.hpp)；每個正額度用獨立新程序 `budget-helper C_FRAME O_FRAME`，`GENESIS_ORT_THREADS=1`、`GENESIS_SHARED_BYTES=cap`。先只核對私人普通檔的身分與長度，不追連結／不接受同件冒充兩件。單一 owner，先 reserve(C)，授予前不讀／配置 C 內容；通過才讀取並持有實際整包，再於子 Scope 以同一 owner reserve(O)，未授予不讀／配置 O，成功才讀取並同時持有兩件。列 sizeof/實際讀取、決策、持有 C／同時持有量、子 Scope 後回 C、外 Scope 後回0，與原 bytes 的見證；不披露字串或個體日誌。真檔整包長度已含 8+32 額外成本，不拿 claimed length 代替實際 bytes。外側生產端事先寫出幀是建立測件，**不計為原生在 reserve 前已讀**。
3. 兩文字條件各四額度，基線先關閉並截斷 WAL，拒絕後以唯讀核對：C−1→拒絕 C、兩幀內容讀0、不得發布 O 或呼叫目標 `Runtime.load_data/save`，既有基線 journal 的 byte 摘要、事件內容／列數、游標、世界值全不變。C 與 C+O−1→只允許整 C，O 0 bytes、無選用 cache 檔；C+O→全允許且確實讀兩件。每臂從相同 baseline journal 的獨立私人副本開始，獲准才驗 C 收據、由 C 以原 API 真重播並儲存；對兩支及既有事件、工作窗重新核對，零必要事件丟失。允許 O 時才另行公布整份 cache；拒 O 仍可單獨從 C 重建它。原 SQLite 合法生成的 keyframes 不是失敗臂偷發 O。**Native 只控制 native request 的整包；Python 隨後實際執行目標提交，兩者非跨程序預留、非線上 Runtime 已整合此政策。** 不測掉電、原子跨進程交易、無上限留存或防禦惡意來源。

## 入口、成本、停損

唯一研究入口 `python -B -m scripts.study_context_ownership NEWDIR`（全新私人目錄）；本機用既有研究 Python、GNU C++ 和已配置 ORT 1.20.1；CPU ≤2、數學/ORT 1 緒、180 s／4 GiB RSS／64 MiB 新產物，包含本機 helper 編譯、各子程序及報告，時間/RSS/磁碟分項。來源與本協議、涉及各層的原模組及 native headers 有執行前後/跨機一致清單。只用不同筆數、幾何無關的小 synthetic fixtures 預檢；鎖定後正式每機每層只跑一次，不因超額、拒絕或差異重跑。若共享環境沒有現成相容依賴，`--replica` 於正式前按三層分別檢查，可只做已相容的完整層：②本機世界及 SQLite 依賴，③另須②和既有**私有可用**的 ORT C++ headers／lib／編譯器，①只需 C3＋CPU PyTorch／NumPy。不得安裝 ORT/套件、改共享 CUDA、傳首機結果、實際物件或完整倉庫；傳已授權的最小研究來源至私人隔離目錄，當地生成資料。兩機不要求 RSS、時間、DB 檔長度相等；比較同一合成輸入的離散、位元與功能判據／版本。缺依賴或超預算＝未驗，不拿另一層遮掩。正式零錯或拒絕才記該硬條件成立；三層分開裁決，有一層不通不報全套通過。

Gemini 與三 Dot 事前質疑已納入：拒絕先讀後領用，本文明訂真 bytes 與負例；FIFO／事件歷史與分支證據分開。兩個批量張量逐列正確即可，不要求一萬對張量物件；當前／峰記憶體含直譯器與分配器，不能推個體獨占，128 字符不固定 token，邏輯緊界不是 OS／GPU 保證。全輪不測學習、情緒真實性、模型品質、選擇性遺忘、10,000 個即時世界物件、跨程序存取控制或一般部署。G5／R5／M1/M2 均不升級。

分工：原生隔離額度 `tests/world_context_budget.cpp` 與 `tests/test_context_budget_native.py`；真 C3／世界／SQLite／獨立報告 `scripts/study_context_ownership.py` 與 `tests/test_context_ownership.py`；不改上述生產模組。
