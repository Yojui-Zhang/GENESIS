# GENESIS First Mind Candidate v0.1 使用說明

這是有限範圍的本機個體研究預覽。個體只從你實際提供的文字事件、明確教學與原生功能收據維持自己的狀態；沒有預先灌入詞句或自動替你作答。不需要 GPU、模型權重、網路或資料庫。

## 開始

建置方式：見 `BUILD.md`。選一個專屬資料目錄（同一個目錄只使用一個程序，勿將備份與私人資料放入程式包），啟動 `./launch.sh "$HOME/genesis-mind-session"`。首次先 `mkdir -m 700 "$HOME/genesis-mind-session"`。目錄已存在時可再次開啟既有檢查點。

以下命令括號內的 `TAB` 代表真正的 Tab 分隔符，不是輸入 `TAB` 這三個字母。命令可逐列輸入，程式回傳實際 JSONL。`reason_zh` 為狀態解釋，`state` 為真實選擇與原生狀態；不以生成文字冒充個體的記憶。

- `create (TAB) A (TAB) epoch1`：建立無預設詞句的個體 A，初始暫停。可加第四欄作顯示名稱（不改原生身分；見 `CAPABILITIES.md`）。
- `resume`：明確允許該個體活動。`submit (TAB) 你自己希望個體認識的詞句`：真正輸入一次。未教過的詞句保留為未知，不會直接執行。
- `teach (TAB) <原句> (TAB) STATUS`：明確教入該句的功能。可用功能：`STATUS` 狀態、`RECALL` 既有記憶、`EXPLAIN` 實際原因。請自行提供詞句，不要將訓練例當成證據。若沒有可回憶或解釋內容，原生功能回覆 `unknown`。
- 再次 `submit (TAB) <你實際教過的原句>`，用 `run (TAB) 1` 啟動一個合法的原生活動。先前未知輸入不能補作工作。
- `grant`：操作員明確配置當前個體的一個有限教學資源（不是付費或外部服務）。`run (TAB) N`（1–16）可在沒有已知工作時，就既有保留需求實際產生教學問題。從該次 `step_receipt.learning.question_id` 取得真實 ID；`answer (TAB) <實際 ID> (TAB) RECALL` 或 `decline (TAB) <實際 ID>`。教學答案只建立映射，不會代替新的使用者輸入而自動執行。
- `correct (TAB) <原句> (TAB) EXPLAIN`：明確修正已有的映射，但同一詞句有未處理排隊工作時拒絕修正，避免執行過期映射。
- `inspect`、`capabilities`、`experience`：只讀查看當前原生個體與實際功能/歷程。`inspect (TAB) A` 可指定查看，但不改選取對象。
- `create (TAB) B (TAB) epochB`：額外建立第二個獨立個體（不是必須）。`choose (TAB) A` 切回。即使 A、B 使用同樣的詞句，也只能由各自明確教學建立不同映射。
- `save (TAB) session.candidate`：保存實際檢查點。`exit`：乾淨離開。再次啟動，同一資料目錄中 `open (TAB) session.candidate (TAB) new_epoch` 恢復所有已存個體；舊教學問題授權失效且不退資源，重新 `choose`、`resume` 後才可活動。此目錄的檔案是私人資料，不會隨程式發行。
- `pause (TAB) new_epoch`：明確暫停選取個體，令舊未回答問題失效；`run` 不會自行提供輸入、答案、時間或資源。

運作上限與原生能力限制請見 `LIMITATIONS.md`。此版本不是背景代理，沒有外部服務的執行權限，也不自行遞迴研發。所有使用時遇到的未知、拒絕與失敗都是有效資訊，請勿將它們視為完成能力。
