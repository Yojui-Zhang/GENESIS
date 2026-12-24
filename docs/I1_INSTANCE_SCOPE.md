# P1 · 內容、實例與還原

基準 f2f3c94，主線 95b6ea0。限記憶體內 C++ 判別，不開庫、不執行 J2、不改 v1。單核 90 秒、輸出 8 MiB、最多三次僅修工程錯誤。

先依 v1 私有 digest 的根列公式重建 idle 配置，須與已封 P0 的 broker_boot.scope.root 相同。比較同配置重建、改配置及逐位元複製。若同配置同摘要，直接用內容識別實例的方案否決。

候選只用原請求的 root 欄承載有版本的實例綁定，保留原內容摘要供稽核。不同新建識別須拒絕原請求與收據。相同實例同鍵可核收據，換鍵不得重置。已知還原或身分連續性未知時，即使帶原活回合也只回未知。刻意複製識別和完整輸入應顯示無法區分，若聲稱單靠副本可識別還原即否決。重跑 f2f3c94 的記憶體判別，不重跑 P0。

## 主控裁決

第一輪通過預登判別，否決單獨採用內容摘要。[試件](../tests/i1_instance_scope.cpp) 用原生配置、初態及 blob 重建私有 World::digest 的固定根列，未呼叫建庫。idle、質量參數 1、e2=1、間隙 100 mm 的摘要與本機 runs/projection-1033d4a/i1-compat-X4zPdXb4/out/log.json 第 2 筆一致（檔案 SHA-256 8325011244923e4f7ce5f33d5b4c517a550d14577427eb831d14733530f8ac5c）。同配置解碼重建相同，改成 105 mm 不同。

[候選](../native/world/instance_scope.hpp) 在可信新建時取 16 B 隨機值，綁定世界名、內容摘要與領域標記。新建兩次的綁定不同，舊快照、舊請求、舊收據均拒絕。原實例同鍵只核收據、改鍵仍已用。這只驗兩次建例，未接實際生命週期，識別值不授權。

**反例**　取消耗前的快照，連同監督端綁定一起複製，消耗後重看舊副本仍會回 ReviewOnly。這不會施力，但足以否決靠內部欄位判定資料新鮮度。拿掉可信綁定時，舊活回合與已有收據都回 Unknown。試件手動移除綁定，不會自動偵測還原。

**停止擴張身分研究。** 保留單監督程序、無整庫還原前提。下一步只處理提交不明的唯讀對帳。區分失去活回合與失去可信實例身分。前者不可補做，仍有獨立可信綁定及查詢權時可查原鍵。後者保持未知。不可從舊檔自行恢復信任，不引入額外可寫權威。

## 重現

```bash
mkdir -p runs
dir=$(mktemp -d "$PWD/runs/instance-XXXXXXXX") || exit 1
export dir
echo "$dir"
/usr/bin/time -f '%e s %M KiB' timeout 90 taskset -c 0 bash -ec '
for t in i1_instance_scope i1_request_scope; do
  g++ -std=c++17 -O2 -fPIC -Wall -Wextra -Wno-deprecated-copy -Inative/world "tests/$t.cpp" $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$dir/$t"
  "$dir/$t"
done' >"$dir/log" 2>&1
rc=$?
head -15 "$dir/log"; du -sh "$dir"; sha256sum "$dir/log"; exit $rc
```

本機 runs/instance-qqGguG62，4.98 秒，峰值 RSS 271512 KiB，目錄 116 KiB，log SHA-256 9d0fc152bbf25367db3acbac9c9d627f791627897cb1953a96848a5eb60f7186。f2f3c94 回歸含 318 個截斷前綴與 23 項判別。未測實庫、競爭或重啟。
