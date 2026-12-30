# GENESIS First Mind v0.2：有限的主動教學請求 (NC18)

此輪使用**同一個**原生 C++17 `genesis_mind`，保留 NC17 個體身分、精確語句綁定、功能經驗、來源信念、資訊目標與真實檢查點，再加上有限未知需求與主動教學請求。未知語句不會自動猜測、執行或透過語言模型解釋。教學請求、教師回答與實際後續功能效果分開紀錄。

## 建置及啟動

從 `research/i1_first_mind` 目錄執行凍結來源的建置命令：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 individual.cpp checkpoint.cpp teaching.cpp nc18/curiosity.cpp mind_cli.cpp ../i1_evidence_belief/source.cpp ../i1_evidence_belief/actor.cpp ../i1_evidence_belief/nc16/inquiry.cpp -lcrypto -o genesis_mind
mkdir -p /tmp/genesis-nc18-demo
./genesis_mind ../i1_evidence_belief/sources /tmp/genesis-nc18-demo
```

請選新的專用目錄，不修改原始研究檔案或其他個體檢查點。NC18 檢查點為 schema v2，**與 NC17 的 schema v1 不相容**，舊檔會被拒絕，不在此輪自動遷移、覆寫或重播。每個 A/B 身分各自保存，仍只在指定目錄讀寫本機檢查點。既有 NC17 指令與功能參閱同資料夾的 `USAGE_ZH_TW.md`。

## 主動學習指令

- `create A`：建立空白個體。已存在檢查點時不覆蓋。或先 `open A` 還原合法 v2 檢查點。
- `curiosity budget 4`：設定可用教學請求餘額 (0–4)。已花費與新設定額度之和不能超過 4；不允許用新預算或重新啟動清零已花費。
- `curiosity on`：啟用未知需求的有限教學請求。
- `ask "<自行輸入的未學語句>"` 或直接輸入該語句整行：具體語句保持原本 UTF-8 位元組。若已學，明確輸入才會呼叫既有功能；未知則保留未知，或依固定 RESERVE 規則提出一次教學請求，不執行功能。
- `pending`：唯讀目前實際等待中的請求 ID。已有一筆待答時重複輸入或另一未知需求不會另外收費或建第二筆請求。
- `answer <實際接收到的ID> OP`：操作者明確回答本筆請求。OP 只能為 STATUS、RECALL、EXPLAIN、VERIFY、STOP；成功只建立精確綁定，不回頭執行當時語句。之後另一次相同語句輸入才可觸發該功能。
- `decline <實際ID>`、`cancel <實際ID>`：明確拒絕或取消一筆請求，不新增語句映射、不當作負標籤、不退費。
- `curiosity off`：停止新的教學請求，並取消當前尚未回答的請求；已學綁定、已花費與觀測記錄保留。
- `status`、`save`、`close`、`quit`：保留既有狀態、明確保存及結束方式；保存時允許記錄待答教學請求（它不是外部已提交功能效果）。

每次 create/open 都產生新的工作階段 epoch；請求 ID 包含身分、epoch 及序號。另一次程序開啟後的舊待答請求被標示 expired，保留已花費及其歷史需求，但不自動詢問、重新扣費或執行。舊 ID、錯誤 ID、重複回答、另一個體的 ID 都不得修改現在待答狀態。此 epoch 只用於此次有界工作階段避免舊回覆重用，並非安全認證機制。

## 如何讀取 JSONL

每次輸出立即刷新，讓外部操作者可依真實 `learning_decision.question_id` 回覆，不預先猜測 ID。所有未知語句列的 `dispatched:false`、`receipt:null` 明確表示沒有功能執行；學習決策包括 action、reason、phrase、question_id（沒有則 null）、seen、budget_before、budget_after。

- EXECUTE_KNOWN：已學精確綁定，另行取得實際功能回執。
- REQUEST_TEACHING：新教學請求，消耗 1 單位預算，並非功能成功。
- DEFER：已有待答問題，保留新或重複需求，不追加問題。
- RETAIN_UNKNOWN：本次仍未知、有界保留或不提出請求。
- STOP：教學預算已耗盡。

`curiosity` 內含 enabled、remaining、spent、observation、serial、epoch、pending_id、pending_phrase，以及每筆需求的 phrase/state/seen/last_seen。另顯示有限好奇心及整體個體邏輯狀態用量；兩者上限分別 4KiB 與 32KiB。這不是整個程序 RSS 的估量。

固定 RESERVE 條件：尚有大於 2 單位餘額時，可首次遇到未知即詢問；餘額 2 以下時要求至少兩次實際未知觀測。每次只允許一筆待答；拒答或取消不會被假裝為功能成功。這是簡單可解釋策略，不是自我訓練得到的最優策略；與同資訊基線的比較、實際效果與限制以本輪原始結果為準。所有測試語句及教師操作由凍結後的獨立測試者提供，本文件不預先示範具體教學句子。

若已有待回答問題，該語句請使用 `answer` 或先 `cancel`，不要同時使用舊版直接 `teach` 介面。避免保留不再需要的待答問題；直接教學屬另一條明示使用流程，不計為自主求知。
