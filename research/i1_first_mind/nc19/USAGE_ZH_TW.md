# GENESIS First Mind v0.3：自傳學習與功能自我模型 (NC19)

同一個原生 C++17 `genesis_mind`，保留個體 A/B、私有精確語句綁定、已確認功能經驗、正式來源信念、有限資訊目標與教學請求。新增有限自傳學習摘要、每個語句／功能的實際使用結果計數、以及執行前的功能能力預測。沒有新增語言模型、模糊推論或外部服務。

## 建置與啟動

從 `research/i1_first_mind` 目錄：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 individual.cpp checkpoint.cpp teaching.cpp nc18/curiosity.cpp nc19/autobio.cpp nc19/self_model.cpp mind_cli.cpp ../i1_evidence_belief/source.cpp ../i1_evidence_belief/actor.cpp ../i1_evidence_belief/nc16/inquiry.cpp -lcrypto -o genesis_mind
mkdir -p /tmp/genesis-nc19-demo
./genesis_mind ../i1_evidence_belief/sources /tmp/genesis-nc19-demo
```

請選一個新的專用目錄，不使用舊研究原件或其他個體的資料。NC19 檢查點是 schema 3，與 NC17/NC18 的 schema 1/2 不相容；拒絕舊檔，不自動匯入、覆寫或重播。

若想用比較易讀的繁體中文模式：

```sh
./genesis_mind --human ../i1_evidence_belief/sources /tmp/genesis-nc19-demo > /tmp/genesis-nc19-demo/session.jsonl
```

`--human` 僅額外將中文提示、結果、實際需要的教學 ID 和執行前預測寫到 stderr；stdout 仍是同一個 JSONL 機器事件，沒有改變政策、個體資料或增加功能動作。預設／`--json` 只輸出機器事件。

## 主動學習與自傳

在既有來源分支使用 `create A`、`open A`，`curiosity on`、`curiosity budget 4`，再輸入自己的確切語句。NC19 新研究分支採用 NC18 實際比較中較簡單的 FIRST 規則：在合法剩餘預算、待答及需求條件內，可於首次遇到未知語句時提出教學問題。不保證任意未來需求分布結果較好。

從真實輸出拿到 `learning_decision.question_id` 後，用 `answer <實際ID> OP`、`decline <實際ID>` 或 `cancel <實際ID>`。OP 為 STATUS、RECALL、EXPLAIN、VERIFY、STOP。回答只建立綁定，不回頭執行；拒答／取消／過期不是功能成敗或負面訓練標籤。另一次完全相同的語句才可觸發實際功能。舊 ID 不會在重新開啟後自動恢復可答權。

- `experience`／`experience last`：查閱真實學習摘要、最後學習紀錄和最後已確認功能效果。這些是唯讀內省，不新增次數或遞迴產生摘要。
- `learned`：精確綁定及已實際使用、成功、未解次數。新綁定可以是「已知但未使用」，不等同成功。
- `capability` 或 `capability OP`：查閱五項現有內建功能的已觀測歷史與現在前提，列出是否已有私有語句綁定。內建功能可被明確指定，不表示未學語句可以直接猜成該功能。
- `predict OP`：唯讀當下的 B0–B3 預測；不執行、不寫入實際次數或新的學習摘要。
- `recall`、`why`、`status` 或已學語句：實際觸發對應既有功能。RECALL/EXPLAIN 優先使用已確認自身經驗／實際決策理由；沒有該內容但有真實保留的學習摘要時才使用摘要，沒有任何內容則保留未知。唯讀功能的真實使用結果會留計數，但不製造已確認功能效果或新的遞迴學習摘要。

相同語句原始位元組只會對應已明確教導的功能；直接輸入整行或 `ask "<語句>"`，命令名稱優先。用 `teach "<語句>" OP`、`correct "<語句>" OP` 進行明確教導、修正。修正真正改變映射的舊／新功能並記錄自傳摘要，該綁定的使用計數重新歸於新映射；功能自己的歷史不被回寫。

## 預測及實際回執

每次明確呼叫五項既有功能時，先發出並刷新 `kind:prediction` 的當下狀態、目標功能、B0/B1/B2/B3 預測，然後只執行該功能一次，再保留實際回執與計數。未學語句沒有這個功能派送。原先明確的本機來源取得 `learn <核准ID>` 仍使用 NC15，不額外當作五項功能預測。

- B0：把已知明確功能當成預計成功（簡單天真基線）。
- B1：只用上一筆自己實際功能回執，無歷史時未知。
- B2：只依目前已觀測且合法的前提預測。
- B3：目前前提加自身實際歷史；歷史不覆蓋已知當前前提或假裝未取得的未來來源。
- SUCCESS／UNAVAILABLE／UNKNOWN 是有限功能預測，不是主觀信心機率。實際成功、未解及拒絕以原始 `receipt.status` 為準，confirmed 仍只表示已確認功能效果。

功能計數 attempts/successes/unresolved/rejected/last 由每筆實際回執更新一次；語句綁定 uses/successes/unresolved 只計入使用該精確綁定的實際派送，不計入直接內建命令或臆測。自傳摘要、目標、學習預算及原本已確認經驗是不同紀錄，不重複計算。

`save`、`close`、`quit` 與重新開啟遵循既有規則：明確保存，關閉不隱式儲存，還原實際檢查點而不從實驗輸出重建，亦不回頭執行未完成的功能。自我狀態最多 8KiB、學習摘要最多32筆，總私人狀態最多32KiB。超出摘要保留額度時只刪減有界的非活躍舊摘要，已花費與合法當前功能不因此被改成未發生。

本階段不代表語言理解、任意功能學習、真實世界自主生存或主觀意識；預測優勢由同資訊實際對照決定。
