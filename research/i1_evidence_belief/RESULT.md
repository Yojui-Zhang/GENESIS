# NC15｜Evidence-grounded belief revision

主審：es912 Codex v4.0（實際 turn 01a2c75c-4595-74b1-8c71-fb395940d40a）。主審要求停止詞彙搜尋最佳化，改為連接真實證據取得、個體信念、歷史保存。以下為限定工程收件候選，非正式里程碑。

## 結果

- 真實 Git 歷史原件五份、139434 bytes，三段祖先關係全部符合。來源欄位由指定文件 L3/L5/L7（或計畫 L3/L5/L9/L14）實際確定性解析取得，逐次完整 SHA256 核對。
- 唯一凍結執行：32 個 native CLI 指令，6 次明確合法取得（5 個不同來源引用；1 次舊資料重取得），全部 132 項固定檢查通過。另有 AL99 不在白名單的拒絕；未讀未取得來源不得成為信念。
- 真實變化依觀測及合法取代關係：WORLD_CORE_G2 → G → I。AL13C 屬同一正式版本 G 且是另一份來源引用，不增加獨立版本票。歷史 AL1.2、AL1.3 保留其值、取得次序及確切引用；重取得 AL12 無新獨立票、無狀態增量、不倒退 B3。
- PROJECT_PLAN 證據 M>C>R 受 planning scope 限定，不能修改架構信念。未知缺件、錯誤範圍及未見歷史版本保留空值。18 筆 belief views：SUPPORTED 8、SUPERSEDED 3、UNKNOWN 5、OUT_OF_SCOPE 2；後者可列出不適用的診斷引用，並非支持該問題。

| 階段 | B0 首次 | B1 最新到達 | B2 版本/值多數 | B3 規範取代 |
|---|---|---|---|---|
| AL12 | WORLD_CORE_G2 | WORLD_CORE_G2 | WORLD_CORE_G2 | WORLD_CORE_G2 |
| AL13 | WORLD_CORE_G2 | G | UNKNOWN | G |
| AL13C | WORLD_CORE_G2 | G | UNKNOWN | G |
| AL14 | WORLD_CORE_G2 | I | UNKNOWN | I |
| PLAN14 | WORLD_CORE_G2 | I | UNKNOWN | I |
| 再取得 AL12 | WORLD_CORE_G2 | WORLD_CORE_G2 | UNKNOWN | I |

## 可重現證據與成本

預登記 16a91707851ce9ba7b41df4668b4c2259d24e9e1；凍結 ccf0f0c2b42457dbdcca56e3335f2ed0270171f8；原件提交 e87cd743a4f063ed58423bfb11acf8a83d317185。FREEZE_SHA256 17 項、ORIGINAL_SHA256 19 項均可重驗。CLI stdout 32 行/61046B，SHA a78c6550c7c446d7d5ef5661a54f351ea57fc1222fad0c16354caf485f56a21f；grader stdout 133 行/6660B，SHA a36ff4724774cff49b2cfe91a103599604394f591f8f86a0e91fae2346ea6655。4 階段與外層 exit 0，stderr 空。CPU 3.42s，wall 3.44s，峰值單程序 RSS147344KiB（編譯器；不是 actor 私有記憶），actor 私有邏輯大小峰值 7450B，來源139434B、原件邏輯190006B，合計磁碟配置385024B。AS 上限256MiB；CPU0；一次實驗，不重跑。

## 實作方式與限制

原生 C++17 CLI 使用明示 learn/inspect/ask/believe/why/history/review/status；只讀已批准本機固定來源，不自由檢索，不依賴 LLM。Actor 可保留切分範圍與證明鏈，輸出 latest observed eligible 而不宣稱目前全世界真值。觀測次序與 formal version 邏輯分開；目前通過依賴已觀察 predecessor 鏈，不用 Git timestamp 或一般最新文件取代規則。此為 in-session bounded private logical ledger，未驗證程序重啟後持久化、8/32/16KiB 極限、真實同範圍未取代矛盾、循環、惡意或毀損來源、未核准提案實際收件、動態 syscall 隔離、自然世界因果學習或主觀意識。CONFLICT 實例 UNVERIFIED；未知資料不應補造。NC14 保留集53筆未使用。NC16 尚未放行。

## Three independent raw-only reviews

三個 Dot 各自用原件反核，沒有重執行 native CLI 或 grader。01 比對5份 Git blob、3段祖先、6筆實際資料取得、30 次顯示引用與當時已見前綴，所有來源及原始行精確一致。02 重建32筆互動的 B0/B1/B2/B3 與18筆 belief views，獨立重算96+5×360+5554=7450B；同資訊直接規範關係查詢可等效。03 核對實際32指令與來源/歷史/錯誤邊界、全部17+19條 SHA256 和資源；結果一致。沒有真正不確定的同權威衝突、也未驗證實際不核准提案原件（AL99 僅白名單錯誤）。Gemini 尚未取得外部資料傳輸許可，本輪未傳送、未列為審查證據。

Root 建議最高限定工程收件 NC15_EVIDENCE_GROUNDED_BELIEF_REVISION_ENGINEERING_PASS；請既有主審裁決並規劃下一工作包，停止無價值文件版本功能延伸；所有正式 HOLD、main 與 AL-1.4 不變。
