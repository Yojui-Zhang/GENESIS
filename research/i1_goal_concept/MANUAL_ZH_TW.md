# GENESIS 本人經驗目標查詢（NC10）

NC10 研究的是既有概念能否回答一個外部指定的小目標，例如「在目前已收到且未直接教過的本人事件中，最近哪個符合我教的詞」。這不是世界動作、任務獎勵、個體自主產生目標或真正自然語言理解。本輪使用 NC06 已封存的合法本人事件依序送入，原始記憶使用簡單固定 16 筆；不採用已拒絕的 R4/M1 升級方案。

取得凍結建置之 goal_cli 及配套 events.tsv 後，使用 UTF-8 命令：

```sh
./goal_cli events.tsv
# 或
./goal_cli events.tsv < commands.txt
```

每行一指令、一行 JSONL 回覆。詞為最多 64 bytes 的有效單一 UTF-8 token，原字節不截斷、不自動翻譯。

| 指令 | 說明 |
|---|---|
| `select A` / `select B` / `select C` | 選擇要教學或詢問目標的個體。 |
| `next` | 只讀下一筆全域原始投影事件，送到其自身 owner；不跳過未選個體、不先讀未來。若目前個體有目標，先依既有教學重新評估固定 scope，沒有新教師答案。 |
| `teach <詞> <source_tick> yes\|no` | 教導已到達、仍保留的本人事件。目標啟動後，不允許直接標記目標 task 事件。 |
| `correct <mark_id> yes\|no` | 明確修正既有標記，原標記保留；不允許藉修正為固定 task 添入答案。 |
| `watch <詞>` | 用原有教學前分類介面觀察該詞。 |
| `memories` / `memory` | 查看目前本人原始記憶及目標狀態，`memory budget` 只列空間成本。 |
| `goal latest <詞> [逗號分隔teacher ticks]` | 啟動一個目標，向仍保留的本人事件詢問最近符合該詞者。例：`goal latest 某詞 0,1,8`；指定的 teaching tick 與已直接標記事件排除於 task 之外。省略 teaching ticks 則不允許主動詢問。所有指定 tick 必須已到達且保留。 |
| `goal status` / `goal resolve` | 查看目前結果；resolve 只是回覆，沒有行動或實庫寫入。 |
| `goal explain` | 顯示固定 task/teacher 範圍、候選計數、每個 task 的支持/否定/未知。這是概念推斷，不是隱藏的正確答案。 |
| `goal clarify` | 若候選問題可嚴格減少最壞可能「目標答案」集合，才提出一個允許的 teacher query_id。每個目標最多一筆詢問，即使問題過期或回答被拒也不恢復額度。 |
| `answer <query_id> yes\|no` | 對當前選定個體的待答教學問題給出明確標記。錯誤身份/ID、過期、已不保留、容量滿、終止均拒絕，不會製造新標記。 |
| `goal cancel` | 明確結束當前目標並放棄待答問題，之後才可啟動新目標。 |
| `quit` | 結束，未讀事件保持未讀。 |

found 表示最新符合的候選被支持且沒有更晚未知候選；partial 表示有受支持候選，但更晚仍可能符合；no_match 必須固定 scope 內全否定；unknown 是資訊不足或範圍缺失；contradiction 是既有教學無法一致解釋。scope_complete 只表示固定目標的捕獲範圍仍在，不是完整生命。

新到達事件不擴張已固定目標。已接受的同一個體事件、教學或修正使待答詢問過期，不能自動重開額度。終止個體不能啟動、詢問或回答新教學問題，只可檢視原有歷史。所有研究驗證的教師標記均為明示人工規則，不是自然人教學、真正任務完成或 First Mind 驗收。
