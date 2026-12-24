# P1 · 僅驗 ACK 後的回合通訊

Codex 單獨，console/i1-intent-wire 自 d9e6f14，排程依公開 main 34c4bb8。發起人授權後以 Gemini Neon Medium 兩個獨立 CLI 對話審查設計摘要，非原始碼審計或兩位獨立人員。科學意見限工程可行，技術意見僅支持通訊試驗。主控不准 J2、SQLite writer、P0 重跑或學習評分。

## 事前約定

只用合成 10 B A 位置封包（tick 11，ready 12，dispatch 12）與受信子程序。沿用 Probe，保留舊探針與既有 Broker 行為。新物件每個程序世代只用一次，禁止複製。精確 ACK、監督端稽核與見證皆成功後才以 Linux getrandom 產生新 16 B 回合識別，要求 Q + ID；回覆 A + ID + 一位元組 0 或 1。ID 只對應本次通訊，不是權限。以單次結束管線確認無尾隨位元，最長 500 ms 收完回答並正常結束，包含分段等待。僅傳回診斷選擇，不保留授權或修改世界。稽核／見證用測試端控制，非真世界授權。

兩個正控為分段回覆 1、正常回覆 0。負控為壞 ACK、稽核失敗、見證失敗、非當期、預先多送、舊三位元組、錯 ID、非法值、重覆幀、斷線、逾時、另一程序重送先前合法回覆。每例再用同物件一次必拒。每個負控不得產生選擇。保留失敗與超時，規約不放寬。單 CPU 每輪 ≤90 秒、暫存 8 MiB，最多三輪只修工程錯誤。任一失敗不升級，不推論串流、行動或學習成效。

## 單次工程收件 · 7e9fdbe

- 14 個新子程序。正常拒絕回 0、分段提案回 1，收發日誌各 27/29 B（含握手），已另核兩次 ACK 與回合識別逐位相同。其餘 12 例依原表拒絕。壞 ACK、失敗稽核、失敗見證、過早、預送、錯 ID、非法值及逾時分別命中相應路徑；舊格式、重複與斷線均不符長度；跨程序回放為錯 ID。14 次再用皆拒絕。
- 3.81 s、293680 KiB 峰值 RSS、暫存 1.5 MiB。原件隔離於 runs/wire-tCgsdsQR。log SHA-256 423bd0f3e77c9c20f5ab80351d6588f95f5b072718f84e01586c3c6e78315780。transport.json SHA-256 d034e6b2d5a7d2ff10bd548cdcf2bd3c9a3e3401c66957ff69f3d7f632216c8b。命令留作追溯，dir 是全新絕對路徑：
```sh
export dir
timeout 90 taskset -c 0 bash -c 'g++ -std=c++17 -O2 -fPIC -Wall -Wextra -Wno-deprecated-copy -Inative/world tests/i1_intent_wire.cpp $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$dir/runner" && "$dir/runner" "$dir"'
```
- 試件僅限可信固定行為。ACK 沿用舊 Probe 等待規則，500 ms 僅涵蓋新要求至正常退出。由 EOF 確認精確長度，不能把退出後的結果用作活會話授權。下一步若需長駐，須另證同程序第二回合、明確訊息邊界與終止規則，不能拿此版代用。回退 d9e6f14，無 DB 遷移。
