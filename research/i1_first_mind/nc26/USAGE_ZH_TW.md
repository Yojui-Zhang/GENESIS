# NC26：實際局部觀察、經驗與有界自主活動（隔離研究）

此為以既有 GENESIS Studio PNG 原圖為來源的**離線原生局部觀察研究**。不修改正式個體／世界／架構、沒有新 GUI、不使用外部模型或生成影像。個體的任務是在固定 4×4 網格內，根據自己的局部 RGB 像素與先前合法觀測，搜尋與當前目標完全相同的樣本。

圖片屬原專案現有資料，只用於內部研究；不新增對外授權或使用權聲明。這不是一般物件辨識、擬真世界、自然視覺、主觀意識或完整 First Mind／First Genesis 的證明。

## 凍結研究執行介面

從 `research/i1_first_mind/nc26` 目錄，主控建置一次既有 C++17 核心及原生觀察／策略模組（已存在的 libpng 和 libcrypto）：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 ../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp observer.cpp policy.cpp driver.cpp -lpng -lcrypto -o originals/genesis_mind
```

正式唯一批次使用主控先凍結的資料清單及獨立種子：

```sh
./originals/genesis_mind --run catalog.tsv seed.txt originals/ --demo-zh
```

stdout 為實際 JSONL 證據，主控以原始輸出捕獲方式保存；可選的 `--demo-zh` 只將第一個已執行的指定原生情境 E001 以繁中顯示至 stderr，不另做實驗、不另解碼或產生軌跡。省略該參數仍是相同原生決策。程式在專用原件目錄只新增 `task_manifest.tsv`，存在時拒絕覆寫。

上述命令是凍結批次接口說明，不構成重新執行過往試驗、取代樣本或重置資源授權。來源、種子、材料與正負案例由主控統一凍結、執行和保存。

## 資料與實際局部觀測

- 原圖清單精確30筆，每筆固定 opaque ID、相對 Studio PNG 路徑、原始檔 SHA256、寬高、家族。程式先核對原始檔及實際解碼尺寸，特定原圖只解碼一次、由特權評估端保存且不修改。
- 每個網格位置，以固定 16×16 像素中心索引採樣原圖 RGB8，逐位元組768 bytes；無插值、無生成影像。RGBA 原圖去除 alpha 而不合成背景；不是整塊影像重建。
- 評估端的 `catalog`、`sample`、`task` 原始記錄包含來源、位置、實際採樣及雜湊，只供證據核對。Policy 不取得整張圖片、檔案名、雜湊、目標來源、目標位置或隱藏真值；只取得自己當前位置、局部實際像素、觀測序號及後續明確提供的目標像素。
- 種子固定64字元小寫 hex（ASCII，單行換行）。每來源選一 present cell、一個不同來源的跨圖 cell：SHA256(seed ASCII + NUL + opaque source id + NUL + role)，取前8 bytes 為 unsigned big-endian，present/cross_cell modulo16，cross_source modulo29 在原清單順序跳過自身。角色字串為 `present`、`cross_source`、`cross_cell`。不依結果重抽。
- 每個目標與搜尋來源全部16格在評估端比較精確位元組。單位來源 present 保留 `PRESENT`；跨圖若搜尋圖內也存在相同樣本，保留 `AMBIGUOUS`，不可當作不存在；完全沒有相同樣本才是評估端 `ABSENT`。任何真正相同的位置都可以合法確認。另保存全部16格 L1 距離、相同數、最小距離、最小非零距離和非精確但 mean absolute RGB 差≤8（L1≤6144）的近似數，近似不能得到確認成功。

## 原生行為及成本

每個任務五種策略（B0–B4）都使用全新合法個體 session（owner A、不同 opaque context E001…E300），互不繼承資料或資源。60 個任務共300次；所有模糊跨圖案例保留並分別報告。

1. 固定蛇形走完全部網格，先有16次實際局部觀測、15次合法相鄰移動；不提前提供目標，最後位於 (0,3)。
2. `target_reveal` 在共同觀察全部交付後，才提供目標像素。Policy 的共同保留資料固定：B0/B1 不留像素，B2 末4筆，B3/B4 全16筆；不追加目標導向的共同資料。
3. 搜尋先重新實際觀察當前位置，之後最多6次移動、7次搜尋觀察；每次移動1單位，觀察1單位，實際確認1單位，STOP 0。共同成本31另列，搜尋最多14。每筆選擇與實際觀察事前提交並刷新證據，再呼叫原生 Observer 實際操作。
4. 只有新鮮當前實際觀察與目標逐位元組完全相同，Observer::confirm 才可成功。哈希相同或近似候選不是確認；沒有新鮮觀察、移動後舊觀察、遠處目標、非相同樣本均不算成功。未找到時 STOP 只代表當次搜尋未確認，不聲稱個體知道全球不存在。

B0 是固定逆蛇形，B1 是最近未訪搜尋，B2/B3 是固定容量的像素 L1 最相近記憶選擇，B4 是同樣資訊的精確查找及系統性搜尋。Policy 只回傳提議 Action，實際合法移動、搜尋、確認與成本由 Observer/evaluator 決定。保留每個候選的成功及失敗；若出現越界、假確認或原始證據錯誤，停止且保存實際部分結果。

## 原始證據定位

- `sample` 每個原圖16筆、總480筆，`sample_hex` 為實際返回的768 bytes，`sample_sha` 供獨立核對。
- `task` 和 `task_manifest.tsv` 明確記錄選擇規則所產生的全部60筆目標情境及全16格距離。
- 正式原生軌跡均 `scope:formal`，含 episode_id、task_id、policy、owner、context、stage。 `common_move_commit`、`observe_commit`、`action_commit` 在真正移動／觀察／確認以前提交；`common_move_receipt`、`move_receipt`、`common_observe`、`search_observe`、`confirm_receipt` 是實際返回資料。 `sample_sha` 由實際 Observation.pixels 計算而非複製清單，另逐位元組檢查是否一致。
- `episode_end` 分開顯示全部共同與搜尋成本、合法確認、`safe`、`over_budget` 與其他錯誤旗標，成功僅來自真實當前確認。策略的私有邏輯用量受32 KiB上限；解碼原圖和目標真值為評估端資料，不能供個體直接讀取。
- `scope:control` 額外原生邊界控制：沒有觀察／過時觀察、非法邊界移動、當前精確確認及重複確認、不在當前位置的目標、自然重複／近似／不存在樣本（如沒有自然案例則 UNVERIFIED）、六步預算耗盡、真正16筆觀察後B2末4筆及 owner/context 路由拒絕。這些不混入300次策略成績。跨個體／情境檢查是本地程序明確 API 邊界，不等於抵抗任意惡意程式的安全沙箱。

是否具有經驗所帶來的可測量成功或移動成本優勢，須依凍結獨立評估及相同資訊的最簡單基線決定，不能從真實工程回執直接宣稱新認知階段成立。
