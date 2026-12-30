# GENESIS First Mind v0.6：有界持續學習與功能性遺忘 (NC22)

同一個原生 C++17 `genesis_mind`，沿用 NC21 有界字面模型、NC20 有限自主活動、明確教學、個體獨立性、合法證據與功能回執。新增明確選擇的有限功能記憶管理，針對每個個體最多 **12 筆目前有效語句綁定**。預設保留舊版滿額即拒絕行為，不暗中刪除。

## 啟動：獨立 schema 5 研究存檔

從 `research/i1_first_mind` 目錄：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 individual.cpp checkpoint.cpp teaching.cpp nc18/curiosity.cpp nc19/autobio.cpp nc19/self_model.cpp nc20/activity.cpp nc21/model.cpp mind_cli.cpp ../i1_evidence_belief/source.cpp ../i1_evidence_belief/actor.cpp ../i1_evidence_belief/nc16/inquiry.cpp -lcrypto -o genesis_mind
mkdir -p /tmp/genesis-nc22-demo
./genesis_mind --human ../i1_evidence_belief/sources /tmp/genesis-nc22-demo > /tmp/genesis-nc22-demo/session.jsonl
```

使用新的專用本機目錄，不改動研究原件。NC22 使用獨立 schema 5 檢查點 `A.fm22`、`B.fm22`；不遷移、改寫或自動載入任何舊 schema 1–4 / `.fm17` 檔案。新建同名 v5 個體仍為空白，不是舊個體升級；`create A` 不覆寫已存在 v5 檔。一般 JSON 模式可省略 `--human`；兩種模式仍與既有 CLI 共用同一實際行為，繁中提示另出現在 stderr。

## 明確選擇記憶策略

- `memory status`：唯讀查看目前策略、使用時鐘、容量、目前可能的合法替換對象和所有有效綁定的順序、實際使用次數、最後實際使用序及保護狀態。
- `memory policy K0`：預設策略。滿12筆即拒絕新的綁定，不替換任何一筆。
- `memory policy K1`：明確啟用依目前入庫順序優先替換最早且合法的被動功能綁定。
- `memory policy K2`：明確啟用依實際派送使用順序最久未使用的合法被動綁定優先替換；從未使用者最早，平手依目前入庫順序。
- `memory protect "<已知精確語句>"`、`memory unprotect "<已知精確語句>"`：明確設定或解除手動保護；不存在或不合法的語句不能藉此建立綁定。

VERIFY、STOP 及必要待答引用具原有不可自動替換界線，不因解除手動保護而變成任意候選。合法候選只從目前個體有效綁定取得，並非從舊歷史或他人個體取得。改變策略或保護本身不替換任何綁定、不執行功能、不收教學費，不觸發自動喚醒；若要重新考慮原有已觀測需求，可以使用合法的 `activity step` 等明確指令。

## 教導與實際替換

`teach "<自訂語句>" OP` 仍是明確教學；`correct "<既有語句>" OP` 是同一精確綁定的明確更正，不算新入庫，不自行替換其他項目；保持原入庫位置、保護及既有使用時序，重設該綁定新功能的使用／成功／未解次數。既有 `curiosity on`、`curiosity budget 0..4`、`ask "<語句>"`、`answer <實際ID> OP` 同樣遵守記憶容量與合法候選。答覆只建立綁定，不回去執行原語句；無合法容量時不支付新的教學請求，現有待答回覆也只在能合法完成的情況下接受。

即使啟用了 K1/K2，只有真正接受且需要新入庫的合法明確教學，或實際有效待答教學回覆，才會替換原有合法對象。無效、拒答、取消、過期或跨個體的答覆不應暗中替換任何一筆；若現有對象全受保護亦不能借模型或歷史繞過。

移除既有功能綁定屬於**功能性遺忘**，不是所有歷史紀錄完全刪除。舊的學習摘要或外部研究輸出可能保留曾有的事實，但不能把它當作目前有效綁定恢復或直接派送舊功能。原語句若再次輸入且已不在有效綁定中，回到未知語句流程；重新教導成功才重新入庫，其新綁定使用計數由零開始。

## JSONL 狀態與實際變更

- 每筆已開啟的狀態輸出新增 `memory.policy`、`clock`、`count`、`capacity`、`full`、`eligible_victim`；候選僅是當下合法替換預覽，不代表已移除。每筆 `bindings` 的 `admission_index` 是目前由舊至新排列的序號，不是永遠不變的身分；`last_used` 是實際派送使用時鐘，未曾使用為零；`protected_binding` 為手動保護旗標。
- `memory.metadata_field_bytes` 只計明確新欄位型別大小，不是程序峰值或完整資料物件實際配置。
- `memory_change` 出現在教導、更正及答覆：`prior_count/after_count`、是否滿額／無合法候選、事前 `admission_possible_before` 與 `eligible_victim_before` 是前提預覽，不保證接受。實際 `admitted` 與 `evicted` 由當次有效綁定前後差異取得，未新增／移除則是 null；`admitted_count/evicted_count` 顯示實際差異數量。這不另外保存被移除綁定。
- 記憶查閱、策略及保護命令回覆 `kind:memory`，不產生功能派送或回執（`dispatched:false`、`receipt:null`、`activity_wake:false`）。
- 實際派送已知語句仍有執行前 `prediction`，之後單次真實回執才更新該綁定的實際使用順序及次數。唯讀 `predict`、`memory status`、`model status/explain`、`learned` 不更新使用時計或樣本。
- NC21 的模型仍僅從目前自身有效被動語句綁定重建；被替換的舊資料不成為模型教學樣本。候選不是執行權，任何未知語句仍不能因模型分數被直接執行。

明確 `save` 保存目前個體的策略、保護、有效綁定、使用時鐘及既有狀態；重新開啟進入真實還原流程，舊待答授權過期且自主活動暫停，不自動重做操作或恢復被遺忘綁定。新個體仍由 K0 與空白綁定開始。

本階段是有限語句功能記憶管理研究，不代表一般自然語言學習、可靠長期最優遺忘、共同意識或完整自主個體。比較三種策略的效益須依凍結的實際研究結果，而不是自行調升驗收或宣稱 K1/K2 必然較佳。
