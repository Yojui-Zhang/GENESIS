# P1 · 主控收件與隔離候選

基準 712e458。來源 [Dot 857cfda](https://github.com/Yojui-Zhang/GENESIS/blob/857cfdad89a0faa0a67cbf05e31c64ad39ad94db/docs/I1_V1_ADMISSION_RETURN.md)。六份 patch、測件及編譯回條的 SHA-256 與交回文件相符。主控從 cca0cac 依次套兩片到暫存目錄，兩次獨立語法重編通過，1.78／1.74 秒，峰值 245440 KiB，暫存 184 KiB。原件仍在 Dot 分支，未連結、未執行。

## 主控變更前約定

只在本隔離分支採用單一 World 所有權與同連線讀取範圍。不接 Broker 或 AxialSource，不公開 Fresh 的 take、路徑、World 或連線。只留持有者，未放行讀權或提交入口。保留舊 API，禁止複製與移動 Tx，交易失敗清理不當成回條。不得變更 schema、純列、codec、solver、submit 邏輯。先在 Dot 暫存候選以型別檢查核對 Tx 是否可複製，再對主控候選檢查上述限制及原 CLI、supervisor 能否語法編譯。任一不符不升級。

每組單核 90 秒，暫存 8 MiB，最多三輪只修工程問題。僅 -fsyntax-only，無連結、執行、庫、IPC、世界作用或模型。未驗項維持 HOLD。

## 結果與取捨

- [Dot 原片](https://github.com/Yojui-Zhang/GENESIS/tree/857cfdad89a0faa0a67cbf05e31c64ad39ad94db/research/i1_v1_admission) 的 fresh_owner 只取 axial_contact.hpp，再套 read_view。新候選的 Fresh 只能移轉持有權，無取出 World 的公開方法。未接正式操作。舊 CLI 仍能走舊路徑，不是新根試驗入口。保留原 Db 讀取策略的封閉與清理，尚無可靠交易結果回條。
- 在兩片連用的暫存基準以 `static_assert(std::is_copy_constructible_v<axial_contact::Tx>)` 編譯通過。原 Tx 有參考成員及析構回滾，複製會共用 Db 卻各有 committed 旗標。這是型別風險，沒有觀察到執行期重複回滾。主控版禁止複製與移動。對照 712e458，純列、解算、建表及 submit 函式文本相同。
- [編譯試件](../tests/i1_v1_owner_compile.cpp)、舊 CLI 和監督端共三個翻譯單元首輪語法通過。5.26 秒，峰值 RSS 247304 KiB，暫存 8 KiB，runs/owner-mTZ46yzQ/log SHA-256 d4af4bab5ea09302218efb7ee98fcd7e052acbe0e4134e7abde6ea177ec625bd。
- 尚未證明保留檔案與 SQLite 實際開啟的物件相同。未驗讀取權、原始欄位類型、回滾結果、真實快照和鎖。禁止將未處理的 legacy fileSHA、IPC、J 或重開舊庫帶入新根試驗。回退 712e458。Dot A–F 均未執行。

## 重現主控檢查

```bash
mkdir -p runs
dir=$(mktemp -d "$PWD/runs/owner-XXXXXXXX") || exit 1
export TMPDIR="$dir"
echo "$dir"
/usr/bin/time -f '%e s %M KiB' timeout 90 taskset -c 0 g++ -std=c++17 -fPIC -Wall -Wextra -Wno-deprecated-copy -fsyntax-only -Inative/world $(pkg-config --cflags Qt5Core sqlite3) tests/i1_v1_owner_compile.cpp native/world/axial_contact_cli.cpp tests/private_observation_supervisor.cpp >"$dir/log" 2>&1
rc=$?
tail -15 "$dir/log"; du -sh "$dir"; sha256sum "$dir/log"; exit $rc
```
