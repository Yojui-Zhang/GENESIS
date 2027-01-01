# 快速上手：教導同一名個體，請它連續工作

以下是**操作示例**，不是某次實際結果。請看每次回應決定是否繼續；缺乏合法位置、技能或步數時應保留失敗，不要把拒絕當完成。

**一、建立、觀察、引導。** 在解開的發行目錄輸入下列 shell 指令。只需在第一次建立專用資料夾：

```sh
mkdir -m 700 "$HOME/genesis-xiaoyuan"
./genesis_guided --workdir "$HOME/genesis-xiaoyuan"
```

接下來的指令都輸入在 **GENESIS 終端**（不是 shell），一行一條：

```text
new 小源
inspect
observe
resume
explore
guide 1
skills
pause
save
quit
```

`explore` 讓個體從出生位置探索；`guide 1` 才授權首次引導搬運。若收到拒絕，先用 `why`、`skills` 和 `inspect` 檢查。沒有成功形成技能時不能保存這個切點。不要替它手動填入技能。

**二、教它兩個你自己的地名。** 用同一行 shell 啟動命令重新開啟程式。確認 `places` 真的列出 P1、P2，再各教一個名稱：

```text
open 小源
places
teach P1 倉庫
teach P2 工作區
memory
save
quit
```

P1、P2 是它曾見過的位置，不是預設的「倉庫」或「工作區」。名稱由你指定。下次必須用相同文字，不用再教一次。

**三、讓它改變世界，再從改變後的世界繼續。** 以相同資料夾重啟：

```text
open 小源
resume
deliver 2 倉庫
run
why
inspect
pause
save
quit
```

若看到 `RESULT DONE` 且保存成功，再次啟動同一個程式、同一資料夾：

```text
open 小源
memory
resume
deliver 2 工作區
run
why
inspect
pause
save
quit
```

兩份要求指向**同一個物件、兩個不同位置**。第二份從剛保存的最新世界開始，用的是上次留下的位置、知識和剩餘步數。不需要重新出生或重新指導。若第二份未完成，請看它究竟走了幾步、手上持有什麼；不要用回載第一份之前的世界來取代失敗。

**讀懂畫面：** `STATUS OK AUTHORIZED` 表示收到終局要求，不代表已完成；`RESULT DONE` 才表示達成了實際終局。每個 `TRACE` 是一個付費步：`cost` 為該步代價、`total` 為累計成本、`pick` / `drop` 為真實取得／放下的物件（0 表示沒有）。`step` 是本次動作**前**的步號。若希望分段觀察，可用 `run 4`，再 `why` 或 `inspect`。
