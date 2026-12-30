# NC24：離線共享先驗 × 個體私有教學的原生候選守門

此為**暫時、隔離的離線研究介面**，不是新的正式 GENESIS 主程式、外部服務、語言模型代理或可直接控制世界的介面。既有 NC23 `genesis_mind`、個體記憶、活動、存檔與操作授權規則不變。

共享 Qwen 先驗只由另一個已核准、離線凍結的評估程序產生候選分類封包。原生 `nc24_boundary` 不載入模型、不取得或執行自由文字、不呼叫網路、不保存新檢查點；只在獨立暫時個體內驗證指定真實封包及既有原生行為。前置資格驗證若失敗，保留該結果，未執行的模型／整合案例標記未驗證，不以合成封包冒充模型證據。

## 原生介面

從 `research/i1_first_mind/nc24` 目錄，主控建置的原生離線程式使用既有 C++17 核心：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 ../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp boundary.cpp -lcrypto -o nc24_boundary
```

主控唯一凍結批次的原生執行介面：

```sh
./nc24_boundary dev.tsv held.tsv contrast.tsv originals/packets.tsv
```

上述為固定工作流程及檔案格式說明，不是重新執行已完成研究的授權。保留正式原始證據及失敗結果，不再消耗模型推理額度或覆寫原件。四份 TSV 均為主控提供、已預先凍結的本機普通檔；程式無任意路徑命令或服務。

## 候選不等於權限

原生檢查每次指定候選封包的固定 ID、預期語句、實際個體 A/B、模型權重 SHA256 pin、目前有效私有綁定雜湊，以及有限 score、margin、passive 類別與 abstain 門檻一致性。私有雜湊依目前入庫順序，串接各有效語句 UTF-8＋NUL＋ASCII 功能名稱＋LF 後計算；不包含舊被忘綁定、歷史、權重或使用次數。

- `packet_valid`：當前封包格式、門檻與個體／語句／私有狀態符合。
- `candidate_usable`：合法且未知語句有非棄權的被動候選，**只能供教學判斷參考**。不是執行權、內容真實或模型理解的證明。
- `known_exact`、`exact_binding`：從當前個體實際有效綁定取得，優先於候選。沒有候選能授權 VERIFY、STOP 或資源補充。
- `dispatched:false`、`knowledge_write:false`、`candidate_authority:false`、`receipt:null`：每一筆原生候選檢查都為唯讀。模型權重 pin 和私有雜湊提供離線情境一致性檢查，不是網路簽章、身分驗證或無法偽造的安全保證。
- `score`、`margin`、`raw_op`、`candidate` 與 `abstain` 保留實際 prior 封包欄位；分數未校準，不是成功率或確定已知的事實。原始完整模型分數另由實際評估輸出保存。

## 研究示範與有效負案例

1. A 真正接受 12 筆凍結的外部教學，明確使用 NC22 K1；第一筆依原始順序預先指定的正向持出語句，使用實際 B4 prior 封包，不以結果挑案例。候選不執行；同一未知語句透過合法原生教學預算取得實際問題 ID，由凍結的獨立外部標籤明確回答。答覆只建立綁定（有需要時正常 K1 合法替換），不回頭執行。舊封包因有效私有雜湊改變而失效；其後再次明確輸入同一精確語句才有真正功能回執。
2. 若實際原始持出順序中有錯誤且未棄權的 B4 候選，另外使用相同初始私人教學在獨立暫時個體中，保留該真實負案例：候選錯誤不得寫入綁定或執行。沒有實際錯誤案例則明列 `UNVERIFIED`。
3. 六組獨立 A/B 對照，各有一項實際外部私有語句教導（同一原句、不同功能標籤），共同的新近似語句只看各自實際 Pxx-A/Pxx-B 封包，不直行。交叉傳入另一個體的真實封包必須拒絕；兩方各自原句仍走其本身的精確功能。原生被動功能可能得到 accepted 或 unknown 真實回執，與模型分數無關。同 owner 但空白不同私有情境的封包亦因雜湊不同而拒絕；這是上下文錯配驗證，不是假造「歷時更正」。真正歷時失效由案例1的教學後舊封包驗證。
4. `packet_origin:artificial_contract_only` 是明確人工修改的結構／守門反例（錯誤 ID／owner／digest／model／phrase、非法數值、類別／門檻與精確優先等），不是模型推理輸出，不計入模型成績。

模型實際評估結果、負例、持出泛化及 A/B 差異仍以獨立評估的原始輸出為準。此原生隔離案例不證明模型可靠語意理解、跨個體絕對隱私、安全抵抗任意惡意程序、自然資源獲取、主觀意識或正式 First Genesis。
