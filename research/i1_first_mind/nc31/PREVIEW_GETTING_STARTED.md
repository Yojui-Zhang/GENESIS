# GENESIS Mind Runtime v1.0 Research Preview — 原生操作說明

這個版本提供有限而直接可操作的雙個體 CLI。使用者自行提供初始明確的表達映射及每次需求，不需要模型下載、額外 Python 推理或重跑整套實驗。程序最多24個研究活動機會；關閉時不會在背景假裝活動。**本版本是單一離線研究預覽，不是正式 First Mind 驗收。**

## 已建置的實際檔案

位於同一分支的 `originals/genesis_mind` 為本批真正編譯與執行的 Linux 原生程式，SHA256 `2f52ab75639b8a50918bf27f7de972940a9310e5e6f030b2676a61c3a64c903e`。使用既有已建置檔案即可，不要為了操作重新執行 `RUN_FROZEN.sh`（該檔案是已完成的一次性研究批次）。需要自行建置時，在 `research/i1_first_mind/nc31` 使用本次實際通過的編譯方式，輸出另存而非覆寫正式原件：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 \
 ../individual.cpp ../checkpoint.cpp ../teaching.cpp \
 ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp \
 ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp \
 ../../i1_evidence_belief/nc16/inquiry.cpp \
 controller.cpp checkpoint.cpp runtime.cpp main.cpp ../nc30/policy.cpp \
 -lcrypto -o genesis_mind
```

## 空白新 session 操作範例（介面說明，未重跑研究）

以下範例不含任何研究教師答案。先建立自己獨立的空白工作資料夾，使用已建置程式的絕對路徑（例如設 `BIN=/實際位置/genesis_mind`）；不要使用、覆寫研究原件中的 checkpoint。以下 `printf` 的 `\t` 產生實際 TAB。

```sh
mkdir mind-playground
cd mind-playground
printf 'create\tB0\tmy-session-start\t目前能力\tSTATUS\t回顧先前\tRECALL\t所做原因\tEXPLAIN\t此刻狀況\tSTATUS\t過往記錄\tRECALL\t說明理由\tEXPLAIN\nresume\nsubmit\tA\t目前能力\nsubmit\tA\t待學的新需求\nsubmit\tB\t此刻狀況\nsubmit\tB\t過往記錄\nadvance\ninspect\nsave\tmy-pair.pair\nexit\n' | "$BIN"
```

每次 `advance` 或 `run` 使用當前已合法提交的完整雙個體活動機會（A/B 各兩條）。新的、沒有學過的確切表達會保留為未知，不會由程式假裝理解。如果原生實際 `TEACH` 回條產生問題 ID，才可由外部操作員依約提供 `respond`；本例不提供自動答案。完整欄位及回條定義看 [USAGE_ZH_TW.md](USAGE_ZH_TW.md)。

明確完成程序離開後，於同一空白專用工作資料夾啟動新程序，提供與先前不同的新 epoch base：

```sh
printf 'open\tmy-pair.pair\tmy-session-next\ninspect\nresume\ninspect\nexit\n' | "$BIN"
```

這會先讀取暫停的兩個合法狀態，再明確恢復；沒有新的完整輸入就不會消耗活動時間或增加資源。每次重新開啟選用新的 epoch base；不要重用過往已經執行過的身份授權 token。這不是抵禦具有檔案寫入權限的人重放歷史的對抗安全機制。

## 真正已驗證的原生示範，不必重跑

同一次正式實驗 E01-C2 有實際 `p01`、`p02`、`p03` 三個程序，各自的 [p01 命令](originals/processes/E01-C2-p01.commands.tsv)、[p02 命令](originals/processes/E01-C2-p02.commands.tsv)、[p03 命令](originals/processes/E01-C2-p03.commands.tsv) 及同名 `.stdout.jsonl` 皆為原始實際結果。PID 470148→470149→470152，`cut08.pair` 與 `cut16.pair` 原件可檢查，非建議在正式資料夾再操作。實際 12 次跨程序重新開啟、六組持續性比較及 12 種負面控制均通過本研究有限門檻，詳見 [RESULT.md](RESULT.md)。
