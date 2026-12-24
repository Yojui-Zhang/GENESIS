## 裁決：CLOSE01 現版退修，最小修正版可進 compile-only 候選

**同意 Gemini 的兩項核心異議。** 根提議方向正確，但還須補齊析構及 `inFlight` 的生命週期漏洞。所有真 SQLite、故障注入、A–C 執行維持 **HOLD**。

本次僅依凍結 diff 與題示 SQLite 官方契約靜態審查，未呼叫工具、編譯、執行或修改檔案。

### 一、CloseReceipt 必須四分

| 條件 | Finding | sqliteCode | 可證事實 |
|---|---|---|---|
| `SQLITE_OK` | `OriginalHandleClosed` | OK | 原有效連線已摧毀 |
| `SQLITE_BUSY` | `OriginalHandleStillOpen` | BUSY | 該次返回時原連線仍活 |
| 其他 rc | `CloseUnknown` | 原 rc | 無足夠契約判定連線生命週期 |
| 未呼叫 SQLite | `NotAttempted` | `nullopt` | 本次沒有 close 呼叫 |

四者均不得直接推導 C/R 結果、DIR 釋放、持久化結果或獨立 rollback receipt。

**BUSY 具體反例：** 尚有 unfinished statement，`sqlite3_close` 返回 BUSY。現版回 `CloseUnknown`，遺失官方已明確保證的 still-open 事實。

**unexpected rc 具體反例：** 假設返回非 OK、非 BUSY，現版保留 `h`，其後 `Fresh` 析構觸發 deleter 再次呼叫 `sqlite3_close(p)`。題示契約不足以證明第二次呼叫滿足 valid unclosed 前置條件。

這不表示 SQLite 已知會在某個特定 unexpected rc 下釋放指標。**正式契約沒有提供足夠保證，就不能證明重用安全。** 同意 Gemini 的風險判定，不猜測未規範 rc。

### 二、最小 ownership 修正

建議在真正呼叫前移出 `unique_ptr` ownership，避免返回後再處理可能失效的指標。

```cpp
std::optional<int> closeOriginalOnce() noexcept {
    poison();
    if (closeStarted) return std::nullopt;
    closeStarted = true;
    if (!h) return std::nullopt;

    sqlite3* p = h.release();
    const int rc = sqlite3_close(p);
    return rc;
}
```

此版本採最嚴格的一次呼叫政策。

- **OK**：不再碰 `p`，可 `owned.reset()`。
- **BUSY**：已知仍活，永久封存，不讓 deleter 自動重試。
- **unexpected**：永久隔離，不再對該指標呼叫任何 SQLite API。
- **代價**：BUSY 確定可能留下未釋資源，unexpected 亦可能洩漏。必須明文接受此代價，DIR custody 繼續保留。

若政策允許 BUSY 的析構重試，則僅 BUSY 可將 `p` 放回 `h`。官方已保證其仍活，但這會使實際 close 呼叫可能超過一次，且析構結果仍不可採信。**本案建議不採此分支。**

另須確認不存在其他保存原指標的 cleanup 路徑。`rollbackNoThrow()` 直接讀 `h`，僅靠 `poison()` 無法阻止它。

### 三、`inFlight` 是另一個必修點

現版存在以下序列：

```text
inFlight=true
→ finishOriginal()
→ seal() 清掉 inFlight
→ closeStarted=true
→ NotAttempted
→ 後續析構仍可能 close
```

更直接的反例是先呼叫公開 `seal()`，再呼叫 `finishOriginal()`，此時原本的 `inFlight` 證據已被清除。

最小要求：

1. `seal()` 不得偽造操作已退出。`inFlight` 僅由實際操作退出路徑清除。
2. `finishOriginal()` 遇到仍在執行的操作，永久撤銷管理權、鎖定此次終止決策，返回 `NotAttempted`，不得銷毀仍被使用的 `World`。
3. 保留既有單一、序列化持有者前提，禁止活動操作期間 move、析構或重入。若不能證明此前提，單一 `bool` 不足以建立安全性。
4. 必須區分「終止決策已消耗」與「實際呼叫過 close」。現有 `closeStarted` 可改名 `finishConsumed`，不必增加通用狀態框架。
5. 若早退分支仍保留 `h`，須明定後續析構是否允許 cleanup。不得宣稱終身沒有 close 呼叫。

| 情境 | 預期 |
|---|---|
| 第一次成功後再呼叫 | `NotAttempted/nullopt` |
| BUSY 或 unexpected 後再呼叫 | `NotAttempted/nullopt` |
| in-flight 拒絕後重試 | `NotAttempted/nullopt` |
| moved-from | `NotAttempted/nullopt` |
| moved-to | 繼承原持有者及已消耗狀態 |
| 原先已 `seal()`，且確實無活動操作 | 可允許首次正式終止 |

前次 receipt 必須由可信 supervisor 在外部保存。後次 `NotAttempted` 不覆蓋前次結果。

### 四、compile-only 能批准到哪裡

現有 `static_assert` 只涵蓋部分型別與可見性。建議再補：

- 四個 `CloseFinding` 成員存在且值相異。
- `CloseReceipt::finding` 型別正確。
- 修正後無參數 private `closeOriginalOnce()` 不可由外部呼叫。現有 `HasRawClose` 僅測 `(true)`，改簽名後可能空泛通過。
- 保留既有 move-only、無 raw handle、無額外授權參數限制。

`finishOriginal()` 是 `Fresh` 的公開方法。註解中的 separately authorized supervisor 目前只是外部信任前提，型別並未實施第二層授權。

**修正後可列 compile-only 候選。** 編譯成功仍無法證明 exactly-once、無析構重試、無重入、BUSY 行為或故障隔離。

### 五、真空 DIR custody 與 A–C

可以整理正式申請材料，尚不足以核准執行。題內未提供先前 custody 原始證據及 A–C 各階段正式准入條款，因此不能代判其已滿足。

至少仍須外部確認：

| 項目 | 缺口 |
|---|---|
| 執行授權 | 有權主體核准 A–C 各階段範圍、操作者、允許操作及停止條件 |
| DIR custody | 原空目錄身分、排他保管、連續性、旁路存取防護及異常後保留責任 |
| 原持有者 | 單一 supervisor、原 handle 與操作證據綁定、不得重開替代 |
| 實測授權 | 真 SQLite、故障注入、隔離環境各自獲准的範圍 |
| 實證 | OK、BUSY、未嘗試、重複、move、析構與隔離路徑的可追溯結果 |
| 退出授權 | 誰可判定 DIR 解除保管、異常資源如何處置及何時允許清理 |

unexpected rc 可透過另行核准的測試替身驗證管理分支，不能據此宣稱真 SQLite 存在該返回行為。

### 最終票決

- **凍結 CLOSE01：退修。**
- **根提議加上述最小修正：支持列入 compile-only 候選。**
- **A–C 正式申請材料準備：可。**
- **A–C 核准、真 SQLite、故障證明、DIR 解除及真資料操作：全部 HOLD。**

最重要的界線是，**管理權永久封存、原連線真正摧毀、交易結果確認、DIR 解除保管，是四個必須分別舉證的事實。**