# P1 · 同一受信子程序的連續回合

Codex 單獨，console/i1-live-round 自 e560207。排程依公開 main 0bdd071。僅替換隔離研究分支的終止式驗證，舊版及測試保留在 e560207。無世界、無 SQLite 作用、無 J2、無持出。

## 事前約定

- 合成 D 10 B（A 本人，捕獲 11、25、39，ready 與派送均為捕獲後一拍）。同一 Probe 在正常關閉前連續三輪，選擇 1、0、1，第二輪分段。另一正控連續 60 輪（捕獲 1、3、…、119），驗 PID、順序與結果。監督端稽核與見證由測試回呼控制。
- D 精確回覆並通過稽核與見證後才發 Q + 16 B 新 ID。A + 該 ID + 0/1 後發 F + 16 B 新確認碼 + 選擇，必須收到 K + 確認碼 + 原選擇，重驗見證，才能回傳。整輪 D 至完成共 500 ms，不得分段重置。新確認碼避免把先前回覆或提前送出的結尾當作當輪確認。K 是定長邊界，晚到資料不能撤回已結束的輪次，下一輪不得接受殘留。任何錯誤封閉，不能補送。只在測試結束時關閉探針。
- 每個負控先成功一輪，再測重複來源、遲派、錯 D、稽核不通過、末見證失效、上輪 A、舊三位元組、非法值、重複 A、錯 K、確認改值、斷線、跨階段慢速逾時、上一輪 K 之後延遲多送。每例不得產生第二個有效選擇，再用須拒。測試端獨立解析兩份成功管線完整收發紀錄。正負控任一失敗不升級。
- 單 CPU，每輪 90 秒、暫存 8 MiB、最多三輪只修工程錯誤。舊版原生世界與 Probe 行為不變，不跑原矩陣。只證受信有限回合傳輸，嚴禁外推至主觀意識、行動授權或無限長存。

## 實測與重現

第一輪即通過。單核編譯及測試共 4.00 秒，峰值 RSS 291584 KiB，目錄 1.7 MiB。兩個程序各自連續 3 與 60 輪，含啟動訊號，監督端送／收分別 135／139、2700／2761 B。獨立解析核對 63 輪、126 個不重複識別值、各自 PID 與正常退出。14 個負控的首輪均成功，第二輪全數按預期拒絕，14 次再用也全拒。慢回覆在 500 ms 截止，延遲重送 K 於下輪讀取被拒。輸入為固定合成訊號，選擇按奇偶預排。

```bash
mkdir -p runs
dir=$(mktemp -d "$PWD/runs/live-XXXXXXXX") || exit 1
export dir
/usr/bin/time -f '%e s %M KiB' timeout 90 taskset -c 0 bash -c '
g++ -std=c++17 -O2 -fPIC -Wall -Wextra -Wno-deprecated-copy -Inative/world tests/i1_intent_wire.cpp $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$dir/runner" &&
"$dir/runner" "$dir" && python3 -IB tests/check_live_rounds.py "$dir"
' >"$dir/log" 2>&1
```

本機 runs/live-NGiNEN5Z 的 SHA-256 如下。隨機碼、PID 與計時會變，不以重跑摘要相同為門檻。

```
7160b445f0a177bee54956077b73bdef8e7954ac575e1cc075fb6b8701ae8c56  log
cebf337d444b2ba85e775fa30b436315aa968ac8b73e4c391268eb509063cee3  long.json
1d75c35c788bcd053eab0147ea921abc9285361c61cc2bd95d79431cbc6dcdb0  split.json
```

期限限制成功回傳，無法搶占阻塞中的同步回呼。K 後才出現的異常不能追溯撤銷先前結果。Probe 暫存完整紀錄，未驗無界運行、正式稽核落盤或跨崩潰恢復。這僅證明活程序通訊，不證明個體記憶、學習或作用權限。
