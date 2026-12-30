# GENESIS First Mind v0.5：個體自己的字面學習候選 (NC21)

同一個 C++17 原生 `genesis_mind`，保留 NC20 既有精確語句綁定、有限事件活動、獨立個體、記憶與合法來源信念。新增可由**目前個體已接受的教學綁定**重新建立的有限字面模型，對尚未精確綁定的語句提出候選或保留未知。

模型只考慮 STATUS（狀態）、RECALL（回憶）、EXPLAIN（解釋）。無外部 LLM、語意字典、網路、GPU、既有評估答案或他人的個體記憶。VERIFY、STOP 等其他現有功能仍可透過既有明確綁定與直接指令操作，但不是本模型的候選類別。

## 建置及啟動

從 `research/i1_first_mind` 目錄：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 individual.cpp checkpoint.cpp teaching.cpp nc18/curiosity.cpp nc19/autobio.cpp nc19/self_model.cpp nc20/activity.cpp nc21/model.cpp mind_cli.cpp ../i1_evidence_belief/source.cpp ../i1_evidence_belief/actor.cpp ../i1_evidence_belief/nc16/inquiry.cpp -lcrypto -o genesis_mind
mkdir -p /tmp/genesis-nc21-demo
./genesis_mind ../i1_evidence_belief/sources /tmp/genesis-nc21-demo
```

同一原生程序的繁體中文輸出模式：

```sh
./genesis_mind --human ../i1_evidence_belief/sources /tmp/genesis-nc21-demo > /tmp/genesis-nc21-demo/session.jsonl
```

stdout 保留同一結構化 JSONL；繁體中文簡訊另顯示於 stderr。請使用新的專用本機檢查點目錄，不改動研究原件。NC21 保留 NC20 schema 4 檢查點，不新增權重保存格式；明確 `save` 後的合法 v4 檔可還原個體原有綁定。舊版 schema 1–3 不相容。既有操作可參閱 `nc20/USAGE_ZH_TW.md`，或輸入 `help`。

## 教導、預測與實際操作

- `create A`、`open A`：建立或開啟自己的個體；存在的檔案不由 create 覆寫。
- `teach "<自訂語句>" STATUS|RECALL|EXPLAIN`：明確提供有效教學。語句內容由操作者自行決定，保持原本位元組。
- `correct "<已綁定語句>" STATUS|RECALL|EXPLAIN`：明確更正已知語句的功能。舊綁定被替換，模型下次從新綁定重新建立。
- `model status`：唯讀重建及輸出本個體目前的模型與有效樣本數、實際權重雜湊等診斷。
- `model explain`：同一唯讀診斷與明確方法及限制說明。
- `predict "<未綁定語句>"`：只查看候選或保留未知。不新增需求、不觸發教學問題、不派送功能。若已有精確綁定，回報原綁定並跳過模型。
- `predict STATUS` 等原本的能力預測指令保留，和語句模型不同。
- `ask "<未綁定語句>"` 或直接輸入自己的語句：只在無精確綁定時先輸出候選診斷，再依原本 FIRST 教學規則處理未知需求。候選不是實際功能或授權。若已啟用合法教學餘額並產生待答問題，請根據實際問題 ID 使用 `answer <實際ID> OP`、`decline <實際ID>` 或 `cancel <實際ID>`，**模型不代替操作者回答**。
- `answer` 建立精確綁定後不回頭執行原語句；其後再一次明確輸入相同語句才沿用原有執行及回執流程。相同語句的精確綁定一律優先於模型。
- `curiosity on`、`curiosity budget 0..4`、`activity on/off/status` 等既有界線不變。

## JSONL 如何判讀

一筆未綁定的 ask 先在原本的 ask 回應前輸出、刷新 `kind:model_candidate`。前者為候選診斷，`dispatched:false`、`receipt:null`、`candidate_authority:false`。真正的待答學習請求仍在後者的 `learning_decision.question_id` 或既有 `activity_receipt.learning`，兩者不要混淆。

模型及查閱行輸出包括：

- `model.before_sha`、`model.after_sha`：同一次實際訓練初始／結果權重雜湊；模型每次自有效綁定重建，沒有跨個體或跨程序快取。
- `model.sample_count`、`training_features`：實際有效教學數及各樣本字面 token、不同特徵、雜湊槽與碰撞診斷。非實際建模時沒有虛構樣本或結果。
- `model.model_bytes`：權重陣列 6156 bytes，固定 1539 個 FP32 參數；與目前個體邏輯狀態合計限制 32 KiB。Fit/Feature ABI 物件大小另外列出，不當作程序峰值記憶體。
- `prediction.raw_op`：原始最高分的類別；`candidate` 只有通過固定門檻才有值。即使有候選也不具備派送權。空模型或無法可靠計算則保留未知。
- `prediction.scores`：固定次序 STATUS、RECALL、EXPLAIN；softmax 的未校準分數，**不是正確率或個體確定知道的證明**。`margin` 為前二者分差，`overlap` 為近鄰特徵 cosine，`lexical_overlap` 為字元集合 Jaccard 診斷；兩者不同。
- `prediction.abstain`：根據來源預登記的固定門檻保留未知。沒有以持出資料調整門檻。診斷中的字面相似度不能建立真實語意或個體行動權。

`model status/explain`、`predict "<語句>"` 不改動綁定、使用次數、需求、預算、已確認經驗或活動狀態。`save` 只保存原有個體資料；重新開啟相同有效綁定可重建模型，相異個體各自獨立。真實重啟仍暫停活動及使舊待答 ID 過期，不自動重播動作。

本階段是從本個體教學產生候選的有限字面分類實作。是否優於最簡單的同資訊基線，須依預登記原始結果判斷；不宣稱自然語言理解、可靠語意泛化、主觀意識或 GENESIS 最終目標完成。
