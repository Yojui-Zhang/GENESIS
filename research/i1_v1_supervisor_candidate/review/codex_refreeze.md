# SUP01 修正後獨立靜態複審

**裁決：GO — 僅限預登記的 4 TU C++17 `-fsyntax-only`。**

就本次提供的 frozen correction diff，先前 B01、B02 兩項阻斷理由均已解除。未發現足以維持原靜態 NO-GO 的新阻斷問題。

本次僅審查所提供的文字差異，未使用工具、檔案、終端機、網路、編譯、執行或 SQLite。

## 1. 原阻斷項目

| 項目 | 裁決 | 靜態審查結果 |
|---|---|---|
| B01 負向操作證據順序 | **CLEAR** | 五個預定負向操作均在後續 witness 前完成實際拒絕及 cleanup 證據檢查 |
| B01 後續讀取失敗造成證據遺失 | **CLEAR** | `recordCommand()` 在後續讀取前輸出並 flush 原始 attempt |
| B02 建構期間提前析構 | **CLEAR** | 建構失敗與成功建構後的 unwind 均有對應的原始 handle 處置路徑 |
| B02 暫時指標生命週期 | **CLEAR** | 固定 Session 的成員順序、實際所有權轉移及成功交接後清除指標符合要求 |
| Legacy 行為 | **CLEAR** | 所示差異未發現既有無 trace 路徑的實質語意改變 |

## 2. B01 — 負向操作與 stale 證據

五個負向案例目前均遵循以下順序。

1. 執行真正的原始管理命令。
2. `recordCommand()` 保存命令結果及當次 attempt。
3. `denied()` 驗證 caller `Unknown` 且 receipt 無資料。
4. `negativeBeforeRead()` 驗證授權及實際交易證據。
5. 執行同一 snapshot 的 `witness()`。
6. 再次檢查 witness 所攜帶的 write trace。

`rejected()` 要求實際 BEGIN 成功、已進入交易、完成 binding、符合指定分支、未到達 append、實際 ROLLBACK 成功、idle、無 statement 且未 poisoned。

尤其 `std::optional<int>` 與 `SQLITE_OK` 的比較要求 optional 已有值，未執行 rollback 的 `nullopt` 無法冒充成功。

| 預登記案例 | head / expected | 必要分支 |
|---|---:|---|
| B duplicate | 2 / 1 | existing、sameBytes、非 stale |
| B conflict | 2 / 1 | existing、不同 bytes、非 stale |
| B missing | 1 / 2 | new、stale |
| C pending | 2 / 1 | new、stale |
| C idle | 2 / 1 | new、stale |

沒有發現將 duplicate/conflict 誤算成 stale，或以單純 `Unknown` 推論零新增的通過路徑。B missing 仍維持獨立案例分類。

**B01 解除。** Caller 的 `Unknown` 未被改寫成已確認拒絕或已確認 rollback。

## 3. B02 — 原始 handle 與例外生命週期

### 建構及交接

`Session` 的宣告順序為 `lease → creation → fresh`，逆序析構使 `creation` 在 `fresh` 析構期間仍有效。固定 supervisor 亦未移動 Session 或按值搬移 Db。

| 情境 | 所示處置 |
|---|---|
| Open 失敗且回傳 null | 無 close 呼叫，無虛構 rc |
| Open 失敗且回傳非 null | 建構子內呼叫 `failedHandoff()`，先 detach，再執行一次 close |
| Db 已建構，後續 World 建構或驗證失敗 | `~Db()` 在 trace 有效期間記錄原始 close 結果 |
| Fresh 建構或交接途中失敗 | 已取得所有權的物件析構時沿用相同處置 |
| Emplace 成功且確認交接 | 驗證原始 handle、trace 及狀態，清除 `handoffTrace` |
| Close 回傳 BUSY 或其他錯誤 | 不重新掛回、不重試、不宣稱已釋放 |
| 已 consumed 但仍有 residual handle | detach 並記錄未呼叫，不偽造 close receipt |

`h.release()` 位於真正的 `sqlite3_close()` 之前，因此後續 `unique_ptr` 析構不會再次關閉同一 handle。

自訂析構函式搭配明確 default move 保留原有 move 可用性。Default move assignment 本身並非通用的 admission 安全保證，但本次固定路徑沒有對帶有有效 trace 的 Db 執行該操作，故不構成本次實際阻斷項。

交接確認失敗時，外層仍走 STOP，沒有將未確認處置升格成成功。

**B02 解除。** 在指定固定所有權路徑及提供的 SQLite open 契約下，未發現具體懸空 trace、重複 close 或失敗後重新使用原始指標的路徑。

## 4. 其餘修正

- **Creation partial evidence**：失敗路徑可輸出既有觀察，optional rc 以 `none` 區分未發生事件。
- **A3**：marker 原始 fd 與具名檔案的 identity 在關閉前比較，後續沿用該 identity，保留真正 EEXIST 與零 SQLite opens 要求。
- **Authority**：census 要求 read 及 trace，trace 未成為獨立授權來源。撤回管理讀取後亦檢查 `!w.pinsDistinct`。
- **Post-close accounting**：正常完成後採用關閉後的 main file size。整體峰值、journal、temporary storage 與輸出上限仍須由外層強制執行。
- **Output completeness**：主要證據有 flush 與 stream 狀態檢查。外層仍須拒絕缺漏、截斷或無法驗證的輸出，即使 exit code 為零。

有一處小型輸出檢查缺口值得明確記錄。`Lease::remember()` 輸出 `LOCAL_LEAF` 後未立即檢查 `std::cout.good()`。正常 open 路徑稍後會檢查，但 A3 可能在該輸出失敗後繼續進入預定的排他 reservation，直到 `emitCreation()` 後才停止。

若要求每次輸出失敗均立即停止，最小修正是在 `remember()` 的 `std::endl` 後加入：

```cpp
require(std::cout.good(),"private leaf receipt failed");
```

此缺口不會使缺失的 A3 證據取得成功裁決，也未形成 B01/B02 的生命週期或權限假陽性。**不阻擋本次 syntax-only 放行。**

## 5. 尚未證明的事項

本次靜態複審沒有證明：

- 四個 TU 確實可通過 C++17 語法檢查。
- 新 frozen SHA、完整原始碼、建置環境或 binary 的一致性。
- 真實 BEGIN、拒絕分支、ROLLBACK、同 snapshot witness 或 close 曾經發生。
- 實際 SQLite handle 與 pathname/inode 的連續身分關係。
- BUSY、未知 close 結果或程序終止後的資源釋放。
- 真實零新增、持久化、故障安全或競爭鎖行為。
- 全部資源硬上限及外層證據完整性。

**8 個 DB roots、14 筆 logical rows、6 筆成功非 root rows、5 個預定拒絕及 1 個非 DB marker，全部維持預登記期望值，實測事件尚未建立。**

## 6. 最終放行邊界

| 範圍 | 裁決 |
|---|---|
| 唯一預登記 4 TU C++17 syntax-only | **GO** |
| Link 或執行任何候選程式 | **HOLD** |
| A–C 真實 fresh-root SQLite 研究 | **HOLD** |
| D–F、IPC、J、舊 DB | **FORBIDDEN** |

Syntax-only 維持原定單 CPU、≤90 秒、≤8 MiB temporary、保留首個錯誤及本次最多一次工程修正的限制。

A–C 仍須取得 owner 對精確範圍與 frozen SHA 的獨立明示批准，並由 master 完成獨立環境、freeze、binary 與外層 gate 驗證。

**SUP01 correction static disposition：B01 CLEAR／B02 CLEAR／4-TU SYNTAX-ONLY GO／REAL DB HOLD。**