# P1 · 版本分派與共用列建構

基準 7d59c7b，主線 b2870e7。先驗現有 v1 能否讓提交和重播共用同一純列函式。只改隔離分支，不新增 writer、不開庫、不動舊編解碼與物理解算公式、不執行 J2。版本只由世界契約決定，不靠單筆來件推斷。未實作的版本一律拒絕。

## 事前約定

- 對照 P0 已封存監督日誌 8325011244923e4f7ce5f33d5b4c517a550d14577427eb831d14733530f8ac5c。取全部有 source_digest 的成功 commit，四根八列，沿用 projection_compat.cpp 參數與輸入。不依新輸出製作答案。根與各列逐項核對原摘要，提交候選與重播的狀態、事件、摘要相同。若不一致，停止採納。
- 拒絕不同設定、外來版本、錯父、錯鍵、改狀態、改事件、改摘要及 P1 候選混入 v1。重跑原請求層及實例回歸。單核 90 秒、輸出 8 MiB，最多三次只修工程錯誤。不得將純函式一致外推為實庫相容。

## 限定收件

[隔離改動](../native/world/axial_contact.hpp) 保留原 World、Tx、append、編解碼及 solver。V1Rows 只從 manifest 解碼並與原始配置逐位元比對。submit 在 Tx 內取得版本，交給 verifiedRows 再共用 next。重播比對 id、parent、鍵、規範請求、事件、狀態與摘要。歷史鍵的解析也交給相同版本。新建和重播共用 root。目前只有 v1，外來版本拒絕，沒有 v2 writer。非提交時的 verify 尚未保證跨查詢的一致快照。

[測試](../tests/i1_row_path.cpp) 在原 P0 日誌取四個 head=1 的 broker_boot.scope.root，以及八個含 source_digest 的成功 commit。對應 idle、pending、restart、ack，六筆 C、兩筆 R，不含 J 或接觸。逐列經純函式重建及回放，12 個封存摘要全相同。每筆拒絕六類異常，另拒錯配置和未知版本，共 50 次。請求與實例回歸均過。只測純函式，未呼叫 World 建構、submit 或 verify，不代表真庫、故障、同時競爭、J1 或 J2 已驗。回退 7d59c7b。

## 重現

```bash
mkdir -p runs
dir=$(mktemp -d "$PWD/runs/row-path-XXXXXXXX") || exit 1
export dir
echo "$dir"
/usr/bin/time -f '%e s %M KiB' timeout 90 taskset -c 0 bash -ec '
for t in i1_row_path i1_request_scope i1_instance_scope; do
  g++ -std=c++17 -O2 -fPIC -Wall -Wextra -Wno-deprecated-copy -Inative/world "tests/$t.cpp" $(pkg-config --cflags --libs Qt5Core sqlite3) -o "$dir/$t"
  "$dir/$t"
done' >"$dir/log" 2>&1
rc=$?
tail -20 "$dir/log"; du -sh "$dir"; sha256sum "$dir/log"; exit $rc
```

第一輪 runs/row-path-hSq8olqv，7.90 秒，峰值 RSS 277880 KiB，目錄 188 KiB。log SHA-256 83dbf48f88574188bdad6dc34f7eb6df026f5504a4558dd977b001e66cd36744。
