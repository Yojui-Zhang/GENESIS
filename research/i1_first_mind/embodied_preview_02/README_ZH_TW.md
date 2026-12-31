# GENESIS 具身個體預覽 v0.2

離線原生程式，適用於 Linux x86-64。你可以把一位帶有舊經驗的研究個體放進新世界，觀察它看見什麼、如何判讀先前學過的符號，以及它最後拿取物件，還是在證據不足時停手。你決定何時往下走，**不替它選物件、下轉向命令或決定答案**。

## 開始：建立第一段生活

在解壓後、看得到 `genesis_embodied` 和 `START.sh` 的目錄中，開啟終端機。預編譯檔需相容的 Linux C／C++ 執行程式庫；不是 iPhone、macOS 或 Windows 的原生程式。可先用 `sha256sum -c MANIFEST.sha256` 核對解壓內容。以下是 **Linux shell** 指令：

```sh
STATE=$(mktemp -d "$HOME/genesis-life.XXXXXXXX")
printf '這次的狀態目錄：%s\n' "$STATE"
./START.sh "$STATE"
```

請留存印出的目錄路徑。啟動後，逐行輸入以下**個體指令**（不是 shell 指令）：

```text
new 2 A
inspect
observe
memory
knowledge
why
resume
step
inspect
pause
save first
quit
```

`new 2 A` 選用第 2 位匿名個體的歷史經驗，請它處理該個體原來的 A 符號。世界是新的；這不是重播舊場景。個體起初暫停，查看不會推進時間。第一次 `step` 不一定是拿取：它可能還得轉身或移動，才看得到足夠線索。`pause` 和 `save` 是分開的；需要保留進度時，請在退出前明確存檔。

**接續原來那一位：** 再次執行 `./START.sh "$STATE"`。如果是不同終端機，請用先前印出的實際路徑取代 `"$STATE"`。進入後依序輸入：

```text
open first
inspect
resume
run 8
why
```

`open` 讀回保存時的個體與世界，先維持暫停。`run 8` 只要求最多八步，不保證有八個動作；若已停下或沒有合理選擇，就不會為了湊步數繼續走。接著可 `pause`、用新標籤 `save second`、`quit`。再次輸入 `new` **不是**恢復進度；要嘗試另一位、另一個符號或新世界，請另建一個空目錄再啟動。

## 螢幕上看的是什麼？

| 指令 | 可以知道的事 |
| --- | --- |
| `inspect` | 來源 owner、這一個世界的 ID、暫停或終止狀態、已走步數、已付代價與當前身體狀態。步數和代價不是同一個量。 |
| `observe` | 身體當下的 5×5 局部視野，以及自己曾觀察到的地圖記憶。現在看不見不等於那裡是空地；過去記得也不等於此刻仍看得見。 |
| `memory` | 該 owner 在舊世界真正經歷的四次教學機會，區分已確認和沒有確認的紀錄；不計為本世界剛做過的動作。 |
| `knowledge` | A、B 各自尚未被舊證據排除的解釋。剩下兩個解釋，不表示它有兩個正確答案。 |
| `why` | 根據此刻能合法得知的觀測、候選解釋與已作出的選擇說明狀況。不透露隱藏目標，也不是替個體編寫內心獨白。 |
| `step`、`run N` | 允許個體自行推進，不是遙控。先用 `resume` 解除暫停。 |

在互動終端機，`observe` 會畫出文字格圖；用管線輸入指令時，每行傳回一個 JSON 物件。讀輸出可先看三處：`steps` 是本世界已走的步數，`expense` 是累計代價，`holding` 為 0 表示空手、1 或 2 表示物件已在手中。`why` 中的 `scouting` 表示還在探索，`at_decision` 表示線索齊了但尚未選擇，`abstained` 表示這次不選。

第 1 至 4 位 owner 各有兩個舊符號，以 `A`、`B` 指其本人的兩個欄位，**不是四位共用一張詞典**。每次新建時只給一次請求。這個版本沒有持續教學或自由對話入口。

## 檔案與備份

- `research_profiles/`：四份來源經驗，只讀使用。[來源說明](research_profiles/PROVENANCE.md) 列出大小、版本與核對方法。
- **你選的狀態目錄**：保存本次身分綁定及 `標籤.ggr`。標籤用 1 至 48 個英文字母、數字、底線或減號；不同狀態不能覆寫同一標籤，請另取新名稱（如 `first`、`second`）。備份時請在暫停、存檔後複製**整個目錄，包括隱藏檔**，不要只複製歷史經驗檔。只用一份工作副本接續；若兩份各自運行，之後就是兩條不同的歷史。
- `genesis_embodied`：隨包原生程式。一般使用不需安裝 Python、模型、GPU 或額外服務。若要自行從附隨的 C++17 原始碼編譯，可用 `./BUILD.sh ./genesis_embodied-rebuilt`，需本機 g++ 與 Linux 基本工具；不會覆蓋既有執行檔。命令列入口也可直接使用 `./genesis_embodied --profiles ./research_profiles --state "$STATE"`。

[繼續看一段生活的範例](examples/FIRST_SESSION.md) · [能力與界線](KNOWLEDGE_LIMITS.md)
