# NC16：原生主動資訊缺口搜尋介面

此介面驗證個體能否在已取得的正式證據不完整時，自行辨識明確缺口、選擇一個有機會補足的本機版本來源，實際取得後重新評估。不是網路搜尋、自然語言理解、外部現行真值或新能力訓練；也不要求政策比同資訊的簡單直接規則更好。

## 操作方式

由主控編譯凍結來源，指定五份正式核准來源所在的 `sources/` 目錄：

```sh
cd research/i1_evidence_belief/nc16
g++ -std=c++17 -Wall -Wextra -Werror -O2 ../source.cpp ../actor.cpp inquiry.cpp active_cli.cpp -lcrypto -o active_cli
./active_cli ../sources < commands.txt
# 或直接互動： ./active_cli ../sources
```

- `open`：查看公共來源選單，僅含不透明 handle、宣告範圍、宣告版本、取得成本及可用狀態。不取得內容。
- `learn AL12`、`learn AL14`：操作者明確取得核准的既有來源。手動取得只允許固定 ID，無任意路徑或外部連線。
- `ask architecture mainline`：唯讀目前已取得證據的信念及來源。在缺少正式版本橋樑時，保留 conflict/null。
- `goal architecture mainline`：設定一則明確範圍、主張鍵的資訊目標。不假設未取得來源內容。
- `budget 1`：給予最多一項自主取得的成本預算（也可設 0）；不得重複增加同一已使用目標的預算。
- `auto`：先由既有證據與公共選單產生一個資訊需求／行動並輸出、刷新緩衝，再依已提交的 handle 進行至多一次實際取得，依正式來源驗證結果更新。不得在看到結果後改寫原決策，不自動改查別份來源。
- `why`：保留原本提交的決策、當時信念狀態與成本，另顯示目前信念與依據。
- `history architecture mainline`：唯讀實際取得的來源版本、雜湊、正式行號與原始證據，依取得順序保留。
- `status`：查看實際取得數、預算、私有邏輯狀態量。
- `stop`、`quit`：停止目標或結束階段，不增加取得行動。已執行過的目標再次 `auto` 會被拒絕。

## 結果界線

凍結示範只由操作者提供 AL12、AL14、目標及一點預算；不在命令中指名中間版本。先輸出 `auto_decision` 的缺口、公共 handle、預算及當時的未解信念，才可取得實際證據。接著 `auto_result` 顯示取得後的來源、剩餘預算與新信念。另有唯讀 `grade_cli.py commands.txt <saved-cli-stdout>` 僅審查已保存輸出，不重新執行個體。

SATISFIED/ANSWER 表示已取得、同範圍且正式關係可支持的值；MISSING_LINK/ACQUIRE 表示有可用來源符合已觀測的明確缺口。UNKNOWN、CONFLICT、UNAVAILABLE、BUDGET_EXHAUSTED 必須保留不確定性或停止，不能把公共版本號視為未取得的內容或真相。

本介面最多一次自主取得、只讀既有核准來源、保留失敗，不修改 main、正式架構或既有 HOLD。私人目標／決策增加量使用有限邏輯狀態估計，不是整個程序的 RSS 或外部公共選單的記憶體大小。
