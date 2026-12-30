# GENESIS First Mind Candidate v0.1 / 操作起點

The exact clean release is `originals/FirstMind-Candidate/` in this branch. It contains 22 exact source files, 8 user docs/scripts, the actually built Linux x86-64 executable, build-platform notice and SHA256SUMS (33 files total). **It is a bounded native research candidate, not formal First Mind acceptance.** It does not require an LLM, GPU, network, server, fixture or teacher script. No runtime experiment/checkpoint originals are inside that package. See the rights notice; no redistribution license is invented.

## 本機從零開始

在已有相容 Linux x86-64、g++ C++17 與 OpenSSL libcrypto 的本機取得此研究分支。先進入 `research/i1_first_mind/nc32/originals/FirstMind-Candidate/`，由套件根目錄驗證 `sha256sum -c SHA256SUMS`。可直接使用已測試的 Linux binary 或依 `BUILD.md` 本機重新建置（未驗證其他平台）。選擇一個新的專用私人資料目錄，不要複製測試者的存檔進去：

```bash
mkdir -m 700 "$HOME/genesis-mind-personal"
./launch.sh "$HOME/genesis-mind-personal"
```

逐行輸入 TSV，以下 `(TAB)` 代表實際 Tab：

1. `create (TAB) A (TAB) my_epoch (TAB) 你自己取的名字`；再輸入 `resume`。
2. `submit (TAB) 你自己想教的原句`，此時未知是正常，不會直接執行。`grant` 給一個明確、有限的學習資源；`run (TAB) 1` 讓個體合法選擇實際詢問。
3. 從 `step_receipt.learning.question_id` 讀取當次真正問題 ID，再輸入 `answer (TAB) <實際ID> (TAB) STATUS`。此後先 `run (TAB) 1` 可觀察沒有待辦時的 idle；重新輸入同一句 `submit` 才有實際工作，再 `run (TAB) 1`。近似但不同的句子仍可能未知；它沒有自然語言理解。
4. `inspect` / `capabilities` / `experience` 查看真正狀態；`save (TAB) personal.candidate`；`exit`。重新開啟同一資料目錄的程式，`open (TAB) personal.candidate (TAB) unique_epoch2` 後 `resume`。以最新合法存檔繼續，舊問題權限失效、不退資源。可以另外建立 B，選擇後獨立教導；並非必須。

所有輸出皆為實際原生 JSONL，中文狀態說明在 `reason_zh` 欄位。不保證所有 RECALL/EXPLAIN 有內容，也未證明主觀意識、跨環境泛化或自發的世界行為。單一 session 共有 4 個明確 grants、每個體 24 個實際活動步數/48 次觀察，保存恢復不重設同一正當存檔的歷史；沒有跨程序全局 anti-rollback。相關限制見套件內文件。

## 真正單次驗證節錄（不是另一場展示）

C01 raw `originals/processes/C01-p01.commands.tsv` + `.stdout.jsonl`：新個體 Maple Desk 的首次原句被記錄為未知，明確 grant 後產生真實付費問題，接受實際答案後 `run 1` 回覆 idle（沒有補做過去）。再次提交相同原句，發生真實 WORK / STATUS / functional.status accepted。提交不同複數尾字的類似原句，仍未知；`run 1` 再 idle。`unavailable` 明確 rejected。這是已保留的獨立合成操作序列，不是實際使用者 FM-R2 證據。實際使用者應自行選擇新的語句、名稱及需求，而非照抄測試答案。

Exact raw archive commit 7e694bf7380ac15678edb7654e8452b0fe50a2c4, binary SHA256 8278737ef6b61f239186bb2f5ac5cf2c285bb188383b7b206bcce3bde45642ae. All study originals and candidate package are separate. Do not run a second formal cohort or treat these instructions as authorization to self-start FM-R2.
