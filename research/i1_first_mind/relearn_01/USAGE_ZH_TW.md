# RELEARN-01 原生個體修正再學習研究介面

本階段驗證有限規則在實際原生映射修正後，是否保留舊證據、拒絕舊權限，並僅根據新的實際獨立示範重新取得有限執行能力。不是通用語言或完整 First Mind。請勿使用真實 Genesis-01 資料；操作在獨立專用目錄，普通模式啟動已固定來源編譯之 `genesis_relearn`（C++17、OpenSSL libcrypto，詳見既有 `RUN_FROZEN.sh`）；不得自行重跑正式研究或以舊快照替代新原生快照。

實際原生指令每行一項，欄位以 TAB 分隔（下列 `<TAB>` 表示 TAB）。讀最後 `result` 與實際原生收據；`UNKNOWN` 不是成功，`historical_status` 的舊/有限診斷也不代表目前可執行。

- `create<TAB>A<TAB>epoch<TAB>符號一<TAB>符號二<TAB>符號三`：建立獨立空白暫停個體，合法身份 A/B/test；epoch 需不同且有界。先 `teach<TAB>精確詞組<TAB>STATUS` 等明確教導三個不同精確詞組與合法 STATUS、RECALL、EXPLAIN，然後 `resume`。
- `demo<TAB>符號甲<TAB>符號乙<TAB>已教詞組甲<TAB>已教詞組乙`：操作者實際示範兩次合法原生操作；確定實際完整收據才加入本階段證據。
- `propose<TAB>符號甲<TAB>符號乙`：只提出當期候選；`confirm<TAB>實際當期ID` 才能真正執行。舊 ID、重複確認、partial/contradiction/invalidated、兩次機會不足均不應執行。同一候選診斷仍可能沒有有效 ID。
- `correct<TAB>已教精確詞組<TAB>另一合法操作`：真實更正會保留過去實際紀錄，重設當前有限規則的證據。若把兩項原生映射實際交換，先更正第一個詞組，再更正第二個詞組。中間出現缺少/重複映射，不可執行。完成交換也不會恢復舊權限，必須由實際新 `demo` 再學習。
- `recall<TAB>A` 或 `recall<TAB>A<TAB>1`、`explain<TAB>A`：查詢自己的真實歷史紀錄與目前有限規則/權限；不改變任何知識、計數或自主權限，不取得其他個體歷史。
- `pause<TAB>新epoch`：明確暫停並撤銷所有舊提案；`save<TAB>my-mind.relearn` 保存合法暫停狀態（只允許安全檔名、單檔256 KiB），`exit` 正常結束實際程序。新程序同一專用目錄，`open<TAB>my-mind.relearn<TAB>A` 以預期身份開啟原本保存的暫停 epoch，再 `recall`/`explain` 驗證並明確 `resume`。恢復不重新執行過去工作、不補造記憶、不回復舊權限；失效、部分證據和矛盾仍維持。
- `work<TAB>精確詞組`：既有單一原生操作、不是研究歷史查詢；其實際 STATUS 成功或 RECALL/EXPLAIN UNKNOWN／真實更正摘要，須如實保存。`inspect` 檢視當前完整研究狀態。普通模式不得使用 `--test`，測試專用故障指令不屬於一般使用流程。

每個體最多24實際原生機會／48到達，研究歷史8筆，不靜默丟棄。新 `.relearn` 與 CONTINUITY 格式分離，不遷移。歷史證據保存及目前有效性是兩件事；恢復後只有真正完整的新學習證據才可能准許明確當期確認。本研究只提供有限、可稽核的行為層證據，未證實主觀意識、開放式社會演化或真實使用者驗收。
