# P1 · 舊請求可否直接承載新權限

基準 3120237。事前固定單核、90 秒、8 MiB 暫存，只呼叫記憶體內的原生編解碼及 validate。不得開庫、提交、執行物理、變更 v1 或新增 writer。先判一個決策：能否把舊請求的 key、型別和註冊碼直接用作 P1 的權限與一次性額度？

- 正控為合法舊 J 請求往返。比較同鍵改值、同內容換鍵、跨世界相同請求。要能區分同鍵異文，換鍵不得創造新作用額度。若未綁世界或未限制同一機會，否決直接沿用。
- 測尾隨資料、未知註冊碼、未知動作，另測末尾換行的識別字是否超出允許字元集合。任一不符保留負例。外來版本僅為標記替換，不冒充新版。沒有新版讀端就不判雙向通過。

## 裁決 · 否決直接沿用

實測合法往返成功，同鍵異文的 bytes 不同，另鍵也通過語法驗證。舊端拒絕 vX 註冊、尾隨位元及未知動作。最後一項失敗，`attempt\n` 通過原生 from + validate，退出 1。舊 safe 的正則末端 $ 允許最後換行之前匹配。保留原始失敗，不調整舊庫解碼或把歷史鍵 trim 成另一鍵。新入口應逐 byte 限制 1–64 ASCII 白名單，保留 root，先拒絕再比較。此失敗不是重複施力證據。

原始碼判讀見 [axial_contact.hpp](../native/world/axial_contact.hpp)。Config 有版本與世界，Request 僅含 principal、key、kind、expect、value，兩個世界的同一請求本身無從區分。World 提交路徑依舊表內鍵找收據，先比原文再查新頭。既有 J 僅允 tick 0 且未施力，狀態上限一次接觸。另鍵通過語法不等於提交成功。既沒有 P1 作用序號，亦沒有新版本讀端。未驗交易競爭、持久消耗、真對帳或雙向隔離。

下步僅驗新格式候選的唯讀判別。分開比較權限範圍、原鍵及規範內容、同根同作用序號。換鍵與換會話都不得刷新額度。拒絕外來版本後才解析內容，不建立第二個可寫權威。

```bash
mkdir -p runs
dir=$(mktemp -d "$PWD/runs/request-XXXXXXXX") || exit 1
export dir
/usr/bin/time -f '%e s %M KiB' timeout 90 taskset -c 0 bash -c '
g++ -std=c++17 -O2 -fPIC -Wall -Wextra -Wno-deprecated-copy -Inative/world tests/i1_request_review.cpp $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$dir/check" && "$dir/check"
' >"$dir/log" 2>&1
```

本機 runs/request-PrIgqCCa，2.12 秒，峰值 RSS 253052 KiB，目錄 44 KiB。log SHA-256 為 `3dd1dcd58d711d61b0c70557a8d3168ece79447f53998ab348a9b8d538a876d1`。舊版預期重現最後一項失敗。
