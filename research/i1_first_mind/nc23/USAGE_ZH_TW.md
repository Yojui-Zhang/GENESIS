# GENESIS First Mind v0.7：有界、明確授權的教學資源續接 (NC23)

同一原生 C++17 `genesis_mind`，保留 NC22 功能性遺忘、NC21 唯讀字面候選、精確教學、實際功能回執與 NC20 有限自主活動。新增**明確選擇的可補充教學資源模式**。使用者或合法外部操作者能明確授權更多教學請求，而不需要擴大每次在手預算；既有預設個體仍維持原本 4 次終身教學上限。

這是有限的教學請求記帳與明確資源授權，不是真實能量代謝、世界資源採集、個體自行獲取資源、付費 API 或自然生存。沒有按時間、自動獎勵、保存還原或歷史產生新額度的路徑。

## 建置、模式與研究存檔

從 `research/i1_first_mind` 目錄：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 individual.cpp checkpoint.cpp teaching.cpp nc18/curiosity.cpp nc19/autobio.cpp nc19/self_model.cpp nc20/activity.cpp nc21/model.cpp mind_cli.cpp ../i1_evidence_belief/source.cpp ../i1_evidence_belief/actor.cpp ../i1_evidence_belief/nc16/inquiry.cpp -lcrypto -o genesis_mind
mkdir -p /tmp/genesis-nc23-demo
./genesis_mind --human ../i1_evidence_belief/sources /tmp/genesis-nc23-demo > /tmp/genesis-nc23-demo/session.jsonl
```

使用新的專用本機目錄，勿改動研究原件。省略 `--human` 可使用純 JSONL；兩模式共用實際程式與決策，繁中提示另輸出至 stderr。NC23 獨立 schema 6 檢查點 `A.fm23`、`B.fm23`，不讀取、遷移或改寫舊 `.fm17`、`.fm22` 檔案；新建同名 v6 個體仍為空白，不代表舊個體升級。

- `create A` 或 `create A legacy`：預設舊式模式，單一個體終身最多 4 次教學請求，保留 `curiosity budget 0..4` 的既有操作。
- `create A renewable`：明確選擇可補充模式，初始累計授權、已支付與餘額為 0。此模式只有在建立時選擇，不提供日後任意切換。
- `open A`：實際還原合法 v6 檔案，模式來自已保存狀態，不因開啟而修改或自動補充；存在的 v6 檔案不由 create 覆寫。
- B 可用同樣指令建立自己的個體，獨立模式、額度、記憶，無法繼承 A 的授權或待答問題。

## 資源授權與有界自主活動

`resource status` 為唯讀查閱，呈現目前模式、累計授權、已支付、餘額與實際問題序號。

`resource grant 1` 至 `resource grant 4` 是唯一新增的**明確外部操作者授權**指令，僅對目前已開啟的 renewable 個體有效。單次授權 1–4，在手餘額最多 4，累積授權上限 16；若整筆不合法，整筆拒絕，不部分補充。負數、零、前導零、正號、超大數字、其他格式皆拒絕且不變更或喚醒。legacy 模式拒絕此新增授權指令；renewable 模式拒絕舊式 `curiosity budget`，不允許以重設餘額方式增加資源。

使用 `curiosity on` 啟用合法未知語句教學，`activity on` 啟用原先有限事件喚醒。實際問答仍由原先觀測未知需求與明確教學機制產生。已啟用活動時，合法明確授權事件可能觸發原來的有限喚醒，原生 FIFO 選擇**此前確實觀測、仍未解且合法的需求**，可能不需要再次輸入原語句；不是 grant 命令挑選需求，也不新增虛構觀測或重置用量。

活動暫停時，grant 只增加合法額度而不喚醒。若仍有待答問題，合法補充仍按容量界線進行，原先的 WAIT_RESPONSE 不代替答覆。每次喚醒仍至多8次、累積活動操作上限64；滿額且無合法記憶替換對象時不得付費出題。實際待答 ID 來自 `ask.learning_decision.question_id` 或 `activity_receipt.learning.question_id`，使用 `answer <實際ID> OP` 或 `decline <實際ID>`、`cancel <實際ID>`。

教學請求當下支付一次。拒答、取消、過期、重複或錯誤 ID 不產生退款。回答只建立合法精確綁定，絕不回頭執行原語句；只有後續明確相同語句才可真正派送，NC21 模型候選仍然沒有任何執行或授權權限。即使教學序號為兩位數，仍須使用當次實際完整 ID，不接受猜測、其他個體或舊程序 ID。

## 讀取原始 JSONL 的資源欄位

所有已開啟個體的輸出新增 `resource`：

- `mode`：`legacy` 或 `renewable`。
- `G`：renewable 模式明確累計合法授權總量；`S`：已實際支付的請求數；`A`：目前合法餘額；`D`：renewable 模式固定為0（不銷毀、不退款）；`serial`：實際問題序號，與 S 相同。
- renewable 的 `conservation` 驗證 `G=S+A`，在手餘額上限4、單次上限4、累積上限16。legacy 的 G、D、conservation 及新增 grant 上限欄位為 null，因未設累計授權帳；保留已支付及餘額的真正數值，legacy 終身上限4。
- `curiosity.renewable` 及 `total_granted` 對應實際模式與累計授權；legacy 的後者為 null，只留下原始核心的內部零 sentinel。
- `metadata_field_bytes` 只計新增明確欄位型別，不是程序峰值。

`resource status`、`resource grant` 輸出 `kind:resource`；授權回報 `requested_identity`、`requested_amount_text`、合法的數值 `requested_amount` 或 null，以及 `resource_before`／`resource_after`，精確呈現當次明確授權前後，尚未進入後續活動。指令本身沒有派送或功能回執（`dispatched:false`、`receipt:null`）。若合法授權觸發活動，原本的 `activity_wake:true` 後另輸出已提交決策、實際套用回執及終止原因；不是同一筆虛構回執。活動決策包含資源狀態戳記以拒絕過時決策。非法授權沒有喚醒。舊式 `curiosity budget` 同樣回報實際前後資源狀態。

`memory status`、`model status`、`predict`、`needs` 等既有唯讀查閱不授權、不新增額度、不派送任何未知功能。NC22 的 K0 預設及 K1/K2 明確選擇仍不變；合法記憶替換不代表全面歷史刪除，不能使資源回復。

## 真實保存、重啟與限制

`save` 明確保存 v6 模式、累計授權、實際支付、餘額及問題序號。真實重新開啟會使舊的未回覆問題過期、暫停活動，保留支出及餘額，不自動重做原問題、恢復被遺忘綁定或補充資源。需要繼續時須再次明確 `activity on`；合法明確授權仍透過 `resource grant`。

本地研究存檔不是不受任意檔案回退／複製的安全憑證。各組策略的實際資源投入可能不同，不能當成相同成本優勢。此階段不代表自給自足或世界資源循環、不證明主觀意識或正式 First Genesis 完成。
