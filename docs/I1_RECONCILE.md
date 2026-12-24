# P1 · 回覆不明時的原鍵對帳

基準 e5de3b0，主線 92aab03。記憶體內原生試件，單 CPU、90 秒、輸出 8 MiB，最多三次只修工程錯誤。不開庫、不執行 J2、不新增 writer。

## 事前門檻

- 可信監督端只留原始規範請求，終止活回合。禁止由查詢者換鍵或重建意圖。僅對原實例原請求有查詢權、紀錄已核且完全相符才確認。相同快照重查結果相同，無寫入或動作出口。
- 無查詢權不得讀收據。失去實例連續性、資料不完整、查無、讀取失敗、非法紀錄、活回合殘留均不得確認。區分同鍵異文與異鍵，二者均不准補做。查無後收到可信收據可重新唯讀核對。測試替身模擬權限及紀錄，不能以其代替真正權威。
- 重跑實例與請求層回歸。任何錯認、未授權讀取或可操作輸出均不收件。

## 裁決 · 只收查詢語義

[Inquiry](../native/world/reconcile.hpp) 在提交前保存原文。查詢不接受替換鍵，先核實例和查詢權，只能輸出查證結論。查無或讀取失敗保持未知。同鍵異文與同一額度的其他鍵分列，皆不回傳外來收據。沒有判定已回滾、授權、重送或寫入的出口。

[試件](../tests/i1_reconcile.cpp) 首輪 14/14，11 次讀取。無實例綁定、錯實例、權限代次不符各零讀取。查無後提供完整相符收據，連查兩次都確認。離線、未核、活回合殘留、錯根、尾隨資料、外實例收據各回未知。同根異鍵與同鍵改回合各自正確分類。回歸兩個既有試件通過，含 318 個截斷前綴及 23 項判別。

限制：由測試替身回傳權限及已核紀錄，未證真實回合銷毀、跨程序有效性或完整性驗證。lookup 傳入原鍵，替身回傳該作用額度的快照。若真正讀端只有原鍵結果，不能由查無推論另一鍵已用。正式讀端必須在同一可信唯讀視圖內核對權限、實例、原文及消耗，不呼叫 submit。整庫還原不支援。

## 重現

```bash
mkdir -p runs
dir=$(mktemp -d "$PWD/runs/reconcile-XXXXXXXX") || exit 1
export dir
echo "$dir"
/usr/bin/time -f '%e s %M KiB' timeout 90 taskset -c 0 bash -ec '
for t in i1_reconcile i1_instance_scope i1_request_scope; do
  g++ -std=c++17 -O2 -fPIC -Wall -Wextra -Wno-deprecated-copy -Inative/world "tests/$t.cpp" $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$dir/$t"
  "$dir/$t"
done' >"$dir/log" 2>&1
rc=$?
head -15 "$dir/log"; du -sh "$dir"; sha256sum "$dir/log"; exit $rc
```

本機 runs/reconcile-EwZK4j8E，用時 7.39 秒，峰值 RSS 271308 KiB，目錄 160 KiB。log SHA-256 636e6d85021b009531a40c98eac718b841d7d3ce56602791961125d3f544d3f9。
