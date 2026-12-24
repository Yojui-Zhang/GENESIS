# SUP01 actual freeze 獨立反審

**最終票決：NO-GO 現凍版，最小修復預登後再凍。NO-GO real DB。**

本次僅靜態閱讀所附預登與 diff，未呼叫工具、編譯、執行或接觸 SQLite。以下均為源碼判讀，不是實測回條。

## 一、具體 blocker

### B01｜負例先讀後驗交易清理，違反 fail-stop

**位置**：`existingB()`、`missingB()`、`pendingStale()`、`idleStale()`。

四處皆採以下順序：

```cpp
denied(...,Result::Unknown);
const auto w=witness(...);
rejected(w.write,...);
```

`command()` 的 `catch(...)` 將不同失敗原因統一回傳 `Unknown`。此時尚未核對 `Attempt` 的 BEGIN、locked branch、append、實際 rollback 與 cleanup，便由 `witness()` 進入下一次 `verifyBound()`。

雖然 `Db::get()` 能攔截 poisoned connection，但不能攔截所有非預期且仍 idle、未 poison 的失敗。例如鎖內完成 binding 後、預期拒絕分支前發生例外，正常 rollback 後仍可能進入 census。

另有回條保存問題：若 cleanup 已 poison，`witness()` 失敗，原 `Attempt` 根本到不了 `rejected()` 的輸出位置。

**最小修復**：負例返回後，直接由既有 trusted friend 在 private 範圍取得該次 `attempt`，先保存、核驗 `rejected()`，通過才允許唯一一次 same-view witness。兩者全部成立才承認內部 Δ0。

不新增公開 getter、不新增交易、不改 caller `Unknown`。

### B02｜factory 交付前例外仍走未核實的自動 close

**位置**：`World::createOwned()`、`Fresh` constructor、`Db::h`、`V1ControlSupervisor::open()`。

具體可達鏈：

1. 原 SQLite open 與 root 建立成功。
2. `createOwned()` 的 `w->verify()`，或 `Fresh` constructor 的 `getrandom()`／binding 建立失敗。
3. `unique_ptr<World>` 或尚未完成建構的 `Fresh::owned` 展開。
4. `Db::h` 使用 `sqlite3_close` deleter，自動丟棄 rc。
5. supervisor 外層才進入 `stop()`。

因此 `stop()` 的 `_Exit` 無法阻止已發生的 destructor cleanup。`Session::fresh` 尚未取得 holder，也無從使用 `finishOriginal()` 核實結果。

這不是正常路徑上的第二次 close，亦沒有證據表明會繼續下一案例；問題是 **交付前已開啟資源的終局無法核實，與預登的 exceptional custody 承諾不完全一致**。

**最小修復**：預登並補足 admission-only 的交付前失敗處置。沿用既有原 handle、一次 close 原則，記錄實際處置結果；無法安全完成時直接隔離至受控終止。不得自動重試、重開、將 destructor 或 process exit 計為已確認 close。若必須另建 ownership 架構才能達成，維持 HOLD。

## 二、其他需修正的 gate 表述

| 項目 | 靜態判讀 |
|---|---|
| 成本上限 | `charge()` 僅累計各 phase 的 main file，`liveCut()` 僅限制單檔。未涵蓋跨 phase、暫存、journal 峰值及輸出。不能宣稱已實施總計 8 MiB gate。 |
| 回條可靠性 | `std::cout` 未檢查寫入／flush 成功，`main()` 仍可能返回 0。外部必須以完整回條驗收，缺漏即 HOLD。 |
| A3 marker | `placeholder()` 的 marker `fstat` 結果未與 `remember()` 的 pathname metadata 直接比較。現有程式能比較 `remember()` 之後的 identity。建議補 `same()`，收緊「原 marker 不變」的證據。 |
| A3 順序 | `phaseA()` 在 foreign rejection 及兩個 checked close 後才建立 A3。若預登的「foreign negative arranged last」指整個 A phase，現碼不一致。最小調整為 A3 前置，或預登明確限定為兩個 live Fresh 的最後一次管理操作。 |

前三項中的資源控管與回條完整性可由真正獨立的外部 gate 承擔，但必須先固定責任與拒收條件。

## 三、正面核對

| 硬門 | 靜態結果 |
|---|---|
| 8 根／14 列 | 符合。A 2/2、B 4/8、C 2/4，另 A3 nonDB。 |
| A foreign | `admissionWitness(*b.fresh,…)` 確實經 `verifyBound → checkRead → checkBound`，不是模擬拒絕。 |
| A pins | 先比較兩個真 holder 的 pin；實際 guard 可因 `owned.get()!=&w` 短路拒絕。不能宣稱實測了 pin hash 比較分支。 |
| A disclosure | foreign 回條僅提供拒絕及 pinsDistinct 等必要判定，`noPayload()` 檢查無列資料。不能聲稱零 SQL。 |
| A3 | 真 `createFresh → createOwned → O_EXCL`，捕捉 `EEXIST`，要求 `opens==0` 且無 `openRc`。 |
| B normal | C → witness → R → witness → disable → original/census Denied，管理權與 sensor grant 分離。 |
| Bdup／conflict | 原 `submitImpl()` existing-key 分支先於 stale；`sameBytes` 區分 exact／different bytes。 |
| Bmissing | 獨立新根，`("missing",2,3)`，原始封存與同快照 absence 的設計正確。 |
| C 兩案 | queued tuple 在首個成功命令前固定，分別先合法 C／R，再 expected1 對 head2。 |
| 交易歸因 | `Tx`、`submitImpl()`、`rollbackNoThrow()` 均在原路徑取證。`optional<int>` 能區分真正 rollback 與預設 OK 的 no-op。 |
| 同快照 | `prefix` 與 `originalLookup(rows)` 使用同一份已完成驗證的 rows；沒有第二讀取連線。 |
| 正常終止 | `finishOriginal → closeOriginalOnce → h.release → sqlite3_close`，BUSY／unknown 不重新掛回、不重試。 |
| 權限面 | 未見新增公開任意 request/path/pin/raw rows getter、第二 writer、J 或 IPC 路徑。 |

`submitImpl()` 的 instrumentation 未見新增 solver、schema、codec、append 或 commit 分岔。

但 `safe()`、`Request::validate()`、原 oracle 來源等完整定義未包含於本次 diff，故只能確認呼叫與預登一致，不能獨立認證所有 literal 的實際可達性及 digest 正確性。

## 四、最小再凍範圍

1. **先驗負例交易回條，再進 same-view read。**
2. 補齊 admission factory 交付前的 exceptional custody／close disposition。
3. 補 marker identity 比較，固定 A3 順序語義。
4. 固定外部總成本、輸出完整性及失敗回條的拒收規則。

維持 **8 真根、14 預期列、5 次預期拒寫、1 nonDB fixture**。不增加案例、不放寬 oracle、不修改正式架構。

再凍並完成獨立反審後，才重新裁定唯一一次 C++17、4 TU `-fsyntax-only`。本輪不放行該組。

## 五、實庫申請前仍欠

- 修復後 exact frozen SHA、完整 diff、固定矩陣及獨立交叉反審。
- 唯一 syntax-only 組的真實結果與工程修正紀錄。
- 獨立核對原格式限制、固定 literal、oracle 及完整交易路徑。
- 另行授權建置、取得 exact binary hash，建立源碼與 binary 對應證據。
- 外部 operator 對 exact freeze／binary／固定 A–C、獨立 original read、census、instance comparison 的明示授權。
- 獨立確認 trusted host、單程序、UID／目錄保管、資源限制、回條保存與終止處置。
- A→B→C 逐階外部驗收及獨立 root release。

內部 pointer、pin、metadata、census 均不得升格為外部授權、持續生命期證明或 SQLite handle-to-inode 證明。

**終票：GO 最小修復預登；NO-GO 現凍版 syntax；NO-GO real DB。正式 HOLD 不變。**