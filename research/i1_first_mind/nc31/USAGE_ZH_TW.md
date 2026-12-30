# GENESIS Mind Runtime v1.0 Research Preview：NC31 持續個體入口

本研究提供一個限制明確的原生雙個體 Linux CLI。每個個體獨立保有已知表達、自己觀察到的未知需求、有限教學資源、待處理工作與已完成工作記錄。可以暫停、儲存、正常離開程序，再由新 Linux PID 載入。它**不是**正式 First Mind 驗收、自主意識證明、正式世界或常駐服務。

## 唯一正式批次及實際展示

主控必須先完成來源凍結、獨立教師輸入及 A 結構准入。正式批次只執行一次：

```sh
# 位於 research/i1_first_mind/nc31
# RUN_FROZEN.sh 執行唯一正式來源建置、原生程序及獨立評分。
python3 -B experiment.py originals/genesis_mind forms.tsv events.tsv priorities.tsv originals/
```

成功/失敗均保存在 `originals/`。六個來源各有三次獨立真實軌跡：C0 不中斷；C1 在完成第 8、16 槽後同程序 pause/inspect/resume；C2 在同一位置實際 save、exit、等待舊 PID 結束，再開新 PID、open paused、inspect、明確 resume。C1 與 C2 使用相同新 epoch 命名，不把原生舊問題誤認成新的授權。`originals/processes/E01-C2-p01.commands.tsv` 及同名 `.stdout.jsonl`，以及 p02、p03，正是指定實際展示的三個程序紀錄，無須重新執行或另造演示。實際 checkpoint 在 `originals/checkpoints/E01-C2/cut08.pair`、`cut16.pair`。原件已包含每個命令、實際 stdout/stderr、程序 PID、returncode 及檔案 SHA；任何較晚回覆及失敗都會保留。

## 只在未來經主控允許的獨立新 session 使用 CLI

正式建置後的 `genesis_mind` 是原生 stdin/stdout TSV→JSONL。下面只是**介面說明**，不應重跑已凍結批次。新使用者需要提供自己的明確初始表達及每次外部輸入，並使用新的空白專用 checkpoint 資料夾。沒有預設外部教師檔案、未來已知輸入或自動回答，也不需要安裝服務。正式實驗的建置命令和資源限制以上述 runner 為準。

在獨立空白資料夾，使用原有編譯出的 executable 絕對路徑，不加 `--test`。每行以 TAB 分隔欄位（以下以 `<TAB>` 表示實際 TAB）：

- `create<TAB>B0<TAB>epochbase<TAB>個體A表達1<TAB>STATUS<TAB>個體A表達2<TAB>RECALL<TAB>個體A表達3<TAB>EXPLAIN<TAB>個體B表達1<TAB>STATUS<TAB>個體B表達2<TAB>RECALL<TAB>個體B表達3<TAB>EXPLAIN`。實際初始綁定由使用者提供，兩個個體使用確切且獨立的表達。
- `inspect` 查看實際狀態；`resume` 明確啟用暫停個體。兩次 `submit<TAB>A<TAB>表達` 與兩次 `submit<TAB>B<TAB>表達` 後，一次 `advance` 或 `run` 消耗**一個**目前完整槽。提交只是暫存，不執行已知功能，也不對未知語義作推測。沒有足夠輸入時 idle，不會自行忙碌或增加時間。
- 若實際輸出 `step_receipt` 中出現 TEACH / REQUEST_TEACHING 的問題 ID，外部教師才可提交 `respond<TAB>個體<TAB>實際問題ID<TAB>answer<TAB>STATUS|RECALL|EXPLAIN`，或 `decline<TAB>STATUS`（拒絕中的 op 只是語法占位、不提供標籤）。在下一次目前輸入前提交；真正 native 回覆收據在完整槽執行時出現。不得用猜測的 ID、替個體自動回答或補執行舊輸入。
- 在槽已完成、沒有未處理提交/回覆時，`save<TAB>checkpoint.pair` 原子保存整對個體及其池。檔名只能為獨立目前資料夾的 basename。明確 `exit` 正常離開；以同一專用資料夾啟動新程序後 `open<TAB>checkpoint.pair<TAB>新epochbase`、`inspect`，最後明確 `resume`。舊質問的授權到期而已支付資源不退款，只有實際未來輸入與新合法請求可造成動作。
- 若不需要退出，可在上述清潔邊界 `pause<TAB>新epochbase`，再 `inspect`、`resume`。沒有額外自動活動或補發資源。

`--test` 是獨立工程負面控制模式，禁止當成正常個體工作入口。本輪十二個控制案例使用實際准入的 E01 表達及原生真實 checkpoint，檢查截短、雜湊、版本、身分、資源守恆、佇列上限、完成工作復活、舊問題、重複釋放、部分寫入、重複 open/idle、錯誤跨身分工作；在相同隔離 B1 控制路徑，實際保存後的舊問題回覆必須拒絕；第 3–6 槽提供其他既有准入未知表達，不重複原 F04，觀察第 6 槽真的取得新資源後能否重新詢問、實際回答及形成獨立私人綁定。沒有法定作用則維持未驗證。這些不算科學樣本。

只有真實持續性證據和全部預登記門檻通過，才可宣稱本次有限資料上的研究 preview 行為成立。不要把存檔本身、line protocol、個體自述或同程序 API 身分檢查擴張為意識、外部安全、跨世界因果或一般智慧驗證。
