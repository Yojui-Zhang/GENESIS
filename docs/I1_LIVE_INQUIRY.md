# P1 · 單一交易接點審查與無作用串接

基準 d230029，主線 753717a。只改隔離分支的 IntentWire 與既有通訊測試。不開庫、不觸及舊 Broker、codec、solver 或交易實作。只判定能否消除第二子程序，讓真回合的識別符在確認後進入候選與原鍵查詢。不得生成可執行授權。

先固定原 3、60 輪與 14 負控。沿用同一 Probe，只有最終確認成功的提案可觸發一次同步回呼。放棄與失敗輪零觸發，回呼內拒絕重入。首組首輪用合成已提交欄位與唯讀替身，獨立核對請求 round 等於管線 Q 的識別碼、同一 PID，查無為未知、同文收據才確認。回歸原對帳測試。單核 90 秒，8 MiB 暫存，最多三次僅修工程錯誤。任何不符不採用。即使全過也不放行 J2。

## 限定結果

[IntentWire](../native/world/intent_wire.hpp) 改借用監督端唯一 Probe。K、末見證和整輪期限檢查通過後，只有提案在封閉期間同步交付 Q id。回呼若拋錯，保持封閉。500 ms 僅限通訊，回呼與交易另計，不能據此主張整個提交延遲。借用物件必須長於 wire，一個會話只持有一個 wire。介面本身無法阻止任意重建，識別碼可複製，沒有授權效力。

[原生試件](../tests/i1_intent_wire.cpp) 的 split 首輪 11→12 由真子程序回覆，串接合成來源與當前頭、候選請求和 Inquiry。查無未知、模擬相符收據確認。[獨立解析](../tests/check_live_rounds.py) 直接比對規範請求內 round 與同程序輸入的第一個 Q，PID 及識別相同。兩組正控各 3、60 輪，收發 135/139、2700/2761 B。提案各觸發一次且無法重入 close，放棄及 14 個失敗輪均無回呼。慢例 500 ms。14 項原對帳回歸全過。沒有啟動 Broker、真派送、交易或物理，固定回覆不證明學習。

## 重現

```bash
mkdir -p runs
dir=$(mktemp -d "$PWD/runs/live-inquiry-XXXXXXXX") || exit 1
export dir
echo "$dir"
/usr/bin/time -f '%e s %M KiB' timeout 90 taskset -c 0 bash -ec '
for t in i1_intent_wire i1_reconcile; do
  g++ -std=c++17 -O2 -fPIC -Wall -Wextra -Wno-deprecated-copy -Inative/world "tests/$t.cpp" $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$dir/$t"
done
"$dir/i1_intent_wire" "$dir"
python3 -IB tests/check_live_rounds.py "$dir"
"$dir/i1_reconcile"' >"$dir/log" 2>&1
rc=$?
tail -28 "$dir/log"; du -sh "$dir"; sha256sum "$dir/log"; exit $rc
```

首輪通過。runs/live-inquiry-lmwZFmZp，6.68 秒，峰值 RSS 302504 KiB，目錄 2.0 MiB，log SHA-256 41ad1967800a6064d2164dfa6c3044c3c00576429c4e8d75c35c469c7d98223e。舊 3120237 純通訊紀錄以原提交的解析器核對。
