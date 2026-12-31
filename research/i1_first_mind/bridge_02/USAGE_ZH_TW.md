# First Mind 研究預覽 v0.2：同一個體的原生教學、操作、修正與記憶

這是 BRIDGE-02 有限研究入口，不是完整 First Mind、AGI 或 Genesis 世界。只在本輪正式驗收、原始資料獨立稽核與主審全部通過後提供實際測過的二進位檔；沒有宣告新增自然語言能力，也未遷移任何既有 Genesis-01。原生受限於本輪的單一個體、固定 3 個合法被動功能、6 筆有限學習證據、24 工作機會、48 需求、1 次明確給予的教學資源；用完則拒絕新動作，不自動重置。每次恢復仍需明確啟用。

## 啟動及真正建立空白個體

請解壓到專屬資料夾，另外建立一個**新的空白工作目錄**。執行包內 `launch.sh` 時在這個工作目錄操作，勿在 Genesis-01、現有專案目錄或含真實個體存檔的位置執行。啟動不會自動教導、執行、讀網路或建立動作。Linux C++17/OpenSSL native 為本輪實際編譯路徑，平台不相容可依包內 `BUILD.md` 自行重新編譯；不表示其他平台已驗證。

正常入口 `genesis_mind --bridge`。每行一個 TSV 指令，`<TAB>` 代表實際 Tab 按鍵（不是文字 `<TAB>`）。每個指令讀至 `kind="result"`；中途的原生收據是實際發生的事，`status="accepted"` 表示該指令接受，仍須看 `step_receipt.functional.status` 才知功能成功、未知或拒絕。中文 `reason_zh` 提供操作結果。開始：

```
create<TAB>A<TAB>my-first-epoch<TAB>X<TAB>Y<TAB>Z
inspect
resume
```

此時仍是空白個體，沒有詞句映射，也沒有已授權教學資源。`X/Y/Z` 是有限研究符號，不是個體已理解的字義。你可以明確用 `teach<TAB>精確詞句<TAB>STATUS|RECALL|EXPLAIN` 建立一個被動功能的映射；如果缺乏歷史，實際 RECALL/EXPLAIN 可回 `unknown`。`submit<TAB>精確詞句` 是一次真正需求輸入，不會自動執行；`run<TAB>1` 明確推進最多一次原生合法工作或付費教學。未知詞句不會猜測操作，也不回填過去需求。

### 給予一次教學資源

在啟用狀態提交一個真正未知的詞句 `submit<TAB>你的未知詞句`，再 `grant`（只允許一次明確資源）、`run<TAB>1`。若實際 `step_receipt.action` 是 `TEACH`，使用此次真正 `learning.question_id`：

```
answer<TAB>實際問題ID<TAB>STATUS
```

可用 `decline<TAB>實際問題ID` 拒答，不會退款或執行功能。答案只建立該精確詞句映射；未再 `submit` 同一詞句之前，不應有其過往工作的成功。真正後續工作由 `submit` 再 `run`。`inspect`、`capabilities`、`experience` 讀取已有狀態，不製造觀察或額外成功。

### 有限示範、提案及修正

成功學到三個不同且唯一的被動操作映射，原有資源已用完、無未回覆詢問和待執行工作，才適用目前有限雙操作橋接。`demonstrate<TAB>X<TAB>Y<TAB>已教詞句一<TAB>已教詞句二` 明確授權兩次真正原生操作，完整實際收據才納入有限示範。`propose<TAB>Y<TAB>Z` 只產生有限推論；有 `proposal_id` 及當前完整權限才可用 `confirm<TAB>實際提案ID` 明確真實執行。請勿把例子當成已學會的固定答案；原生根據現有實際證據決定。未知、部分、矛盾、已消耗或失效提案，不能執行。`recall<TAB>A<TAB>1` 是讀取自己的第一筆真實有限學習記錄，`explain<TAB>A` 是當前有限證據/權限；皆不增加原生工作或新記錄。這與以已教詞句觸發的原生 RECALL/EXPLAIN 功能不同。

`correct<TAB>已教精確詞句<TAB>新合法操作` 是真正更正；它保留過去記錄、停用舊有限規則。重複/缺少功能映射時，雙操作會拒絕；就算恢復三個唯一映射也不能直接恢復舊權限，必須用真正當期 `demonstrate` 證據重新取得。有界 6 筆學習記錄滿載時不靜默丟棄舊證據，不要藉重建或改名繞過上限。

### 保存、結束及繼續

```
pause<TAB>my-paused-epoch-1
save<TAB>mind.bridge
exit
```

正常啟動**新程序**，在同一個專屬目錄：

```
open<TAB>mind.bridge<TAB>A<TAB>my-open-epoch-2
inspect
recall<TAB>A<TAB>1
explain<TAB>A
```

新 epoch 需合法且與保存的不同；存檔是 `GMBRIDGE1` research 包絡，含原生獨立個體及有界真實證據；與 `.candidate`、`.continuity`、`.relearn` 不相容，不做跨格式遷移。開啟後為暫停，不回放舊工作/教學、不退款、不執行舊提案。確認狀態後 `resume` 才能繼續。普通模式沒有測試故障注入指令。請選擇真正最新存檔、獨立安全備份；此研究沒有全域防回滾、惡意寫入或多程序寫入保障，原子檔案替換不等於所有斷電情境安全。若讀取失敗，不要覆寫原檔，先保留原檔及實際原生回覆，交由研究主控分析。

## 如何確認此預覽來自實測

發布包的 `SHA256SUMS`、`BUILD_PLATFORM.txt`、`RESULT.md` 對應主審接受的同一實際批次和同一二進位，不額外重跑案例製作示範。`RESULT.md` 將原生功能實際成功和純操作順序分開，載明 UNKNOWN/拒絕及研究資源；真正個體使用結果仍需操作者經驗。本包不附真實個體存檔、教師答案、正式 harness 或 evaluator，也不將固定示範當通用自然語言。
