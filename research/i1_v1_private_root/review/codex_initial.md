## DIR01 獨立反方裁決

**結論：凍碼有限靜態通過，附條件 GO；目前執行仍 HOLD。** 我未發現必須修改凍碼、才能進行此次限定試件的域內決定性反例。存在一項需由根 Dot 明確接受的觀察判讀限制。Gemini 超時不能計作通過，亦未取得根 Dot 明示放行。

本次僅審閱所附 source 與預登，未使用工具、存取本機或執行任何操作。

### 一、逐項裁決

| 項目 | 裁決 | 理由 |
|---|---|---|
| `/`、`/tmp` 錨定 | 有限通過 | 持有 FD、nofollow、路徑與 dev/inode 比對完整。 |
| 新目錄取得 | 有限通過 | 128-bit 隨機名稱、`mkdirat` 排他建立、失敗不重試，初檢核對 0700、UID、device。 |
| A/B 同時存活 | 通過 | 兩個 FD 同時持有，身分不同且 marker 缺席。 |
| Mode | 通過 | 實際變更及復原權限，驗證拒絕與永久封存。 |
| Replace | 通過 | 原 FD 存活，同名新目錄身分不同，`RENAME_NOREPLACE` 防覆寫。 |
| Regular / Link | 通過 | 排他建立普通檔，懸空連結以 nofollow 辨識，均要求具體 `LeafPresent`。 |
| 封存 | 通過 | `sealed` 單向，復原後直接拒絕。 |
| close / cleanup | 有限通過 | 成功路徑明確 checked close，清理逐件核身且不遞迴。 |
| ACL / 跨 UID | 未證明，符合預登 | 無實際跨 UID 存取試驗，未檢查完整 ACL、capabilities 或 FSUID。 |
| 計數 | 通過 | 6 初始接受、4 拒絕、4 封存，共 14 次。 |
| 真 DB、IPC、J、A–F | HOLD | 本試件不能解除任何一項。 |

### 二、尚未封閉的具體反例

**1. 觀察切點與拒絕歸因**

`Lease::checkFresh()` 依序檢查祖先、held FD、同名路徑及 marker，沒有共同原子切點。

例如同名路徑在 `fstatat(parent,name)` 後被置換，最後 marker 查詢仍作用於原 FD，該次可能回傳 `Accepted`。兩次檢查之間的 ABA 亦不可見。這在預登排除的干擾模型內，不能外推為連續控制。

另有較實質的判讀問題：

- Mode／Replace 預期均為 `DirectoryLost`。
- 該分類同時涵蓋 `fstat`、`fstatat` 異常及真正的身分／模式不符。
- 若負控制切點恰遇 `EIO` 等錯誤，仍可能取得預期分類，最終 SUMMARY 通過。

因此，**可以證明受控擾動下觀察到拒絕，不能嚴格證明該次拒絕必然由指定比較式觸發。**

若根 Dot 將預登的「unexpected OS state, stop」嚴格適用於負控制內的 syscall 錯誤，則此點轉為 **修碼後再凍結才 GO**。

最小修正位置為 `Lease::Finding`、`Lease::checkFresh()`、`label()`。將目錄 `fstat/fstatat` 失敗分流為 `DirectoryUnknown`，同樣永久封存，保留 Mode／Replace 僅接受 `DirectoryLost`。不增加試件、次數或權限。**反方偏好此嚴格解讀。**

**2. 同名路徑及 inode**

- `mkdirat → openat` 間沒有原子取得新目錄 FD 的保證。同 UID 或特權者可先換入另一個相同模式、相同 UID 的目錄，使 `original` 從一開始就記錄替身。
- Replace 移走原目錄後，其他 UID 仍可能搶占空出的名稱。sticky bit 不保留空名稱。但 `mkdirat` 或復原時的 `RENAME_NOREPLACE` 會失敗停止，沒有覆寫陌生物件的正常流程。
- 持有原 FD 足以支撐本次同時存活的身分比較。`dev/ino` 不能充當跨生命週期的永久身分，也不能區分所有 mount alias。

**3. close 與 cleanup**

- 成功路徑有 checked close。例外展開時 `Fd::~Fd()` 忽略 close 結果，故失敗收據不能宣稱所有 FD 均確認關閉。
- `named → unlinkat` 仍有 TOCTOU。同 UID 干擾可在核身後置換物件。此反例已被試件信任域排除。
- Link 沒有持有 symlink 本身的 FD，單憑兩次 stat 也不能排除干擾下的 inode 重用。
- `STOP ... uncertain scratch retained` 僅能表示可能殘留，不能證明實際殘留數量。失敗時不得補做猜測式清理。

以上不要求擴充此次 cleanup 架構。

**4. ACL、跨 UID**

Linux 一般 POSIX access ACL 下，0700 的 group class mask 會限制 named user/group 的有效權限。不能直接斷言存在 ACL 就一定能穿透 0700。

但繼承的 default ACL、Mode 暫時改成 0750 時可能生效的群組權限、能力集、FSUID 和安全政策均未覆核。`getuid()==geteuid()!=0` 也不足以證明程序完全無特權。

本試件只含人工空目錄，這些限制可以保留。不得據此認證正式主管的跨 UID 隔離。

### 三、放行邊界

我建議根 Dot 採以下決策：

- **現凍碼執行：HOLD。** 優先解決上述 `DirectoryLost` 吞併非預期 syscall 錯誤的問題。這是唯一建議列為執行前修正的項目。
- 若根 Dot 明確裁定預登只要求分類拒絕，接受其歸因限制，則技術上可有限 GO。不得事後因實驗結果而改變解讀。
- 修碼則重新凍結、記錄 hash 與必要的差異覆核，維持原分母及失敗政策。
- Gemini 首輪無內容超時如實記錄，不能折算為第三份支持意見。依原限制完成根控討論程序及明示放行。
- 保留原始資源限制、原始輸出與失敗收據。科學失敗不得轉列工程重試。

即使全數通過，證據上限仍是**指定 Linux 環境下，可信單程序能取得人工私有目錄，並在指定觀察切點拒絕受控失效及維持封存**。

### 四、下一個最小核心依賴

建議優先取得或實作 **正式主管的啟動與管理授權來源綁定**，沿用既有 C02 邊界，不重驗 MDM，也不新增 World。

可在 DB、IPC、J 全部 HOLD 下推進：

1. 靜態追溯正式主管唯一入口、執行身分、管理讀取範圍及 `ManagementPermit` 的實際取得來源。
2. 在另行批准的候選中，實作主管取得真實目錄 custody、持有至 checked close、失效永久拒絕的生命週期，停在任何 SQLite 呼叫之前。
3. 確認未授權入口及任意 OUTDIR 無法取得正式管理資格，缺少授權來源時維持拒絕。

其中**真正的主管啟動批准及獨立管理讀取授權，必須由有權者提供**。程式內建常數、私有建構子、自簽收據或自行產生 token 都不能替代。

實際 SQLite path identity、唯一原始 connection、輔助檔案及交易返回證據，仍須等相應真 DB 試驗另行批准。

**最終反方票：現版 HOLD，單點修正後支持限定一次 DIR01。真世界及其他原始禁令全部維持。根 Dot 保留最終裁決。**