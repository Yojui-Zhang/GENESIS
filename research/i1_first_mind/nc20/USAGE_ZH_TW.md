# GENESIS First Mind v0.4：有限事件驅動的自主活動 (NC20)

同一個原生 C++17 `genesis_mind`，沿用 NC19 精確語句、自傳學習、功能使用次數、能力預測、正式來源信念與單次目標。新增**由真實事件觸發、可等待也可停止**的有界自主活動：當已有未處理需求或明確授權的資訊目標，即可在合法資源及狀態下重新考慮，不需要使用者重輸同一未知需求。

這不是背景常駐程序、排程服務、模型訓練、網路代理或自由生成世界目標。活動只在合法觸發事件後同步有限執行；不因等待而忙迴圈或臆造時間／新觀測。

## 建置及啟動

從 `research/i1_first_mind` 目錄：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 individual.cpp checkpoint.cpp teaching.cpp nc18/curiosity.cpp nc19/autobio.cpp nc19/self_model.cpp nc20/activity.cpp mind_cli.cpp ../i1_evidence_belief/source.cpp ../i1_evidence_belief/actor.cpp ../i1_evidence_belief/nc16/inquiry.cpp -lcrypto -o genesis_mind
mkdir -p /tmp/genesis-nc20-demo
./genesis_mind ../i1_evidence_belief/sources /tmp/genesis-nc20-demo
```

繁體中文格式只額外顯示實際提示（stderr），JSONL 保留在 stdout：

```sh
./genesis_mind --human ../i1_evidence_belief/sources /tmp/genesis-nc20-demo > /tmp/genesis-nc20-demo/session.jsonl
```

請使用新的專用本機檢查點目錄，不改動既有研究原件。NC20 檢查點為 schema 4，與 NC17–NC19 的 schema 1–3 不相容，會拒絕舊檔而不暗中遷移或覆寫。舊版功能指令仍可參閱 NC19/18 使用說明。

## 啟用、等待與主動續作

- `create A` 或 `open A`：建立獨立空白個體，或實際還原合法 v4 檢查點。已存在個體不由 create 覆寫。
- `curiosity on`／`curiosity budget 0..4`：原本的未知語句教學啟用及剩餘預算。已花費加餘額不能超過4；不重置已花費。
- `activity on`：明確開啟自主活動，立即執行一次有限喚醒以考慮目前真實狀態。此後新的有效未知觀測、接受的教學回覆／取消、有效資源或目標變更、確認的本機來源或功能效果，都可觸發有限喚醒。
- `activity off`：暫停新的自主活動，不暗中取消既有待答教學問題、不修改已授權目標或重置已花費。
- `activity status`：唯讀活躍／暫停、累積自主操作數及目前決策預覽，不執行預覽。
- `activity step`：明確喚醒，至多一次實際套用動作。
- `activity run 1..8`：明確喚醒，指定最多1至8次實際套用動作。即使暫停也只回報 STOPPED，不自行開啟。
- `needs`：唯讀此前確實觀測的未知需求，包括 first_seen、seen、last_seen 以及未解、待答、拒答、取消、過期等狀態。
- `pending`：唯讀目前真實待答問題。查閱、預測、回憶、狀態等動作不是新的自主喚醒事件。

當使用者第一次明確輸入未知語句，仍由 NC19 的 FIRST 規則在合法預算及待答界線下提出請求。若有其他未知需求因待答或預算不足而保留，後續明確回答／拒答或補充合法餘額時，可由活動依 FIFO 選擇此前未解需求，無須使用者重輸。這是對原有觀測的重新考慮，不新增虛構觀測或 seen 次數。拒答或取消不會自動再問。

實際請求 `question_id` 取自當前 `ask.learning_decision` 或 `activity_receipt.learning`，以既有 `answer <實際ID> OP`、`decline <實際ID>`、`cancel <實際ID>` 回答。回答只建立精確綁定、可能讓下一個已觀測需求取得教學，不會回頭派送原語句。已學功能仍須新的明確相同語句呼叫。

## 獨立合法目標及決策輸出

`learn AL12`、`learn AL14` 等核准來源取得，`goal architecture mainline` 和 `budget 1` 仍使用既有 NC15/16。若有實際啟用、未用且有明確預算的合法目標，有限活動可優先執行一次既有 VERIFY；教學待答不妨礙該獨立目標。這不是任意新目標，也不代表已知未觀測來源值；取得仍必須先完成實際提交，再使用既有驗證來源。

每次普通命令輸出 `activity_wake:true` 後，另有一段有限原始事件：

1. `activity_decision`：從目前已觀測狀態提交活動決策、選擇原因、已套用數及有限邏輯用量；若要查證，包含原有功能預測。這筆先輸出、刷新，再可能執行。
2. `activity_receipt`：僅實際套用的動作才有回執，明確分別顯示學習請求或既有功能結果。VERIFY 的真實來源取得仍另有既有 `commit` 先於讀取。
3. `activity_end`：本次喚醒的終止原因及已套用數量。每次至多8次，整階段自主活動操作上限64；實際教學預算另受4次累積上限約束。

可能決策包括 VERIFY_GOAL、REQUEST_TEACHING、WAIT_RESPONSE、WAIT_RESOURCE、QUIESCENT、STOPPED。等待及停止不套用動作、不新增收費、不改寫個體狀態。只有已觀測需求及明確授權的現有目標能造成實際操作。FIFO 為本機簡單預設，其他策略的固定資料比較以原始結果為準，不聲稱所有需求順序下較佳。

## 保存與真正重啟

`save`、`close`、`quit` 保留既有明確保存規則；還原時自主活動一律暫停，必須再次明確 `activity on` 才可續作。舊待答 ID 過期且不重新收費或自動出題；原有自主操作數、實際收費、已學綁定、已確認經驗及目標狀態保留。不自動重播完成的 VERIFY 或原語句。

本研究尚未證明無人輸入的持續背景活動、世界自主演化、自然語言理解、任意自我目標或主觀意識。
