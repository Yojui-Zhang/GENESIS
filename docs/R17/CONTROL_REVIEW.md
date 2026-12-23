# R17-P 主控回條｜實體來源與期限互通

**裁決：P1 物理證據 UNKNOWN；P2 跨實作時效互通 HOLD。** [預登記](https://github.com/Yojui-Zhang/GENESIS/blob/98b1c30be120c150dde5dc8b7999a9f9d5dabbc5/docs/R17/PAPER_ENTRY.md)的兩個紙面問題已收件。第一個必要但未提供的證據，是**有權取得的獨立實物徑向讀數，以及能為該次讀數的誤差上界 e 背書的校準來源**。這不是輸入矛盾、實驗失敗、無法製造此零件或實物間隙不足的證明；也不是新實驗入場資格。未放行實物安全判定、經驗重用、世界寫入或任何正式升級。

## P1｜N 介面追溯與 Q 獨立反證

依預登記只取一件凍結 R6 工件，本輪 N/Q 都追至[共同 BASE 的首列](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/results_reuse/r6_live.json#L10-L35)：seed 17、請求半徑 .82 格，檔案 blob `63f37e0fdcfb2840fbd4dd1a65827a8f53b930dc`，mesh 摘要始於 `23f6f6dd`，量規摘要始於 `6796decf`。**這些是供審查識別的檔案索引，不是給個體求解的線索。** 未按模型結果換樣、調參、重播或製造實物。

| 必要條件 | 原件能證明的事 | 實物／具身層裁決 |
|---|---|---|
| 物件版本與目標 | 生成收據、mesh／量規摘要、請求半徑與標準探針比較可追。預設軸由請求中心與格距建立；原請求與固定探針是兩個目標。[R6 協議](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/R6_LIVE_PROTOCOL.md#L7-L14)、[原生綁定](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/native/world/bore.hpp#L134-L164) | 數位幾何和假設軸可定位；未取得實物基準系對準、量規版本與被測物追溯，不可替代物理對位 |
| 尺度、取得方式與成本 | 生成路徑檢查 `meters_per_unit` 為空，研究世界再指定尺度。[產物與研究設定](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/native/world/bore.hpp#L104-L129)。[彙整程式](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/scripts/check_world_live.py#L58-L85)從生成報告抄錄 elapsed_ms、peak_kib；兩者是演算成本 | 尺度僅合成設定；同一數位工件不自動有實物公尺標定、探頭、原始取樣或物理取得成本 |
| 誤差、全截面覆蓋、全域斜率 | [兩算法對照](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/tests/world_live.cpp#L11-L15)共用同一網格與軸；[error_m 寫出處](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/tests/world_live.cpp#L41-L42)是這兩種算法的差。[軸向投影](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/native/runtime/axial_channel.hpp#L5-L21)讀所有既有三角形 | 零數值差不是探頭 e=0，域內沒有物理覆蓋半徑 ρ 或獨立全段斜率證明。不能從裁判容量、預期 PASS、資產 ID 或呼叫者的 covered 位元反推合法感測 |
| 血緣、權限與有效期限 | [Gravity60 的 Reading](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/genesis_lite/sensor_binding.py#L10-L35)明示是合成位移／速度；[比對來源](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/genesis_lite/sensor_binding.py#L87-L110)與[校準說明](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/genesis_lite/world/cross_calibration.py#L1-L4)不使兩個標籤／時間戳變成物理獨立的量測。原生數位 binding 綁收據、尺度和密度 | 缺可核的探頭／校準發證者、原始讀數取得血緣、授權讀者／撤銷狀態、適用工件／有效時段。公開除錯表可讀，不等於個體有讀取全部已知網格或裁判真值的權限 |

**N 反駁：** 即使精確知道數位件的最小距離 C，也不能把它當成全段剖面的斜率證明。平坦剖面與在其他位置急升的剖面可以有相同 C；兩個離線算法得到相同 C 仍不能區分。數位網格可供離線裁判，不等於實物感測介面。

**Q 反駁：** 具有相同局部合法讀數的兩個情形，若未測位置可藏內凸，安全結論仍可能相反。[同族舊負例](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/G2_SECTIONS.md#L126-L135)中，中央截面看不出整段的九組三角形相交；z=0 的 64 個方位不涵蓋其他高度和連續方位。這不是把該舊樣本算作此次新增物證。[先前的條件界](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/A3_SOURCE_REVIEW.md#L75-L82)須先有獨立的 e 與 ρ；[R16 的規律是假設](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/R16/DISPATCH.md#L34-L38)，不能由該件出證。

**主控採納兩項反駁。** N/Q 指向同一件和同一個最早缺口，不是兩筆獨立的實物讀數。[架構鎖定](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/ARCHITECTURE_LOCK.md#L214-L222)要求分清觀測、數值離散、模擬、校準及個體讀權。僅將可定位的數位欄位標為「模擬／離線」，其餘必要實物證據未驗；不得為了湊齊一列而填入離線裁判真值。若日後取得完整台帳，也僅能另裁入場。

## P2｜I 的時間契約、反駁與採納範圍

[N 的 through](https://github.com/Yojui-Zhang/GENESIS/blob/c4b570585974bbdb9f978cae1bbfe7e8f6c74fba/docs/R16/N/binding_fixture.cpp#L15-L45)含右端點；[Q 的 until](https://github.com/Yojui-Zhang/GENESIS/blob/5d46a57bc835a55c24f16c6b0c909c26dd5c5761/docs/R16/Q/binding_check.py#L29-L50)不含右端點，並對已驗證的目標工作。既有共同案例都正確，沒有測過把相同端點數值視為同一物理時刻。**採納保留來源型別與證明義務，不宣稱已實作共同儲存／快取。**

- **收據必須描述甚麼：** 區分有限、無界、未知；保留上下界各自開／閉。綁定 clock_id、epoch／boot、單位、精確有理解析度、量化規則、合法查詢域、時鐘不確定性與漂移；分開取得、簽發／收件、使用時間。必須可追證據／發證者及修訂、物件／幾何、相對軸與尺度、校準與覆蓋、讀者、授權與撤銷。
- **何時才可轉：** 在明示且可信的同一有序時基中，對宣告域的**每一個可查物理時刻**皆維持有效集合的隸屬性，且讀權／撤銷結果不變。需要精確保序對映；不得引入會改變判定的額外可查時刻、捨入或漂移。離散閉區間 [a,b] 只有在 b 的下一個可查 tick 可表示且上述條件成立時才可寫成 [a,succ(b))。若只是縮短區間，必須標「保守子集」，不得稱等價。
- **紙面負控（沒有執行程式）：** 同一離散整數格上，[4,5] 與 [4,6) 在 3、4、5、6、7 的 membership 都為「否、是、是、否、否」。[5,5] 是單點、[5,5) 是空集，不能常數互換。反向端點提供錯置／矛盾的收據須 REJECT；有限最大值、原有無界或未知、連續時間、不同 epoch、倒退／失同步、或時間誤差跨過到期點，不得盲做 +1，無法證明等價就 INVALIDATE 共享重用。
- **先驗權限及輸入：** 未獲授權的讀者先 DENY，不洩漏區間或理由中的被保護資料。對有權讀者，負／零半徑、負間隙、單位或上限不符等非法目標先 REJECT，不得送給 Q 的內部受控夾具。換成合法新目標時只用仍有效的量測區間重算，不能重用舊結論。授權撤銷、校準／工件／時基改變均需重新判定。

**本輪外部反駁與 I 回應。** 在已授權的 AGY 1.6.3、Google OAuth、Gemini Neon (Low) 限縮空目錄工作階段，停用超額點數、不使用 API 金鑰，只交付公開抽象契約。這一次有一個成功模型回合（23.39 秒），不是[先前 11.03 秒的端點上界加錄](https://github.com/Yojui-Zhang/GENESIS/blob/98b1c30be120c150dde5dc8b7999a9f9d5dabbc5/docs/R17/PAPER_ENTRY.md#L37-L43)。Gemini 提醒一秒與一毫秒的 successor 不能混用，而且不同的時間標籤不會讓同一來源成為獨立物理量測。I 補充：10.5 秒不是整秒格的原生可表示值，必須先定實際查詢域與量化；若兩種解析度對**所有可查時刻**等價，不應把「表示不同」直接判為不可轉。主控採納集合等價和來源獨立性的證明義務，不把模型意見當測試數據。跨系統時效交換仍 HOLD。

**交付邊界。** 本回條為三方紙面盤點、一次交叉反駁及主控裁決；唯讀文件／程式來源，不是重新執行 R6/R16。未取得新物理資料，沒有新增數值實驗、訓練、GPU、外部付費調用、世界變更或對 M1／M2、A3 等的放行；不改 R16 首封及既有回條。

**唯一下一包。** Q 對治理的反駁成立：缺外部來源不是 A3 失敗或耗盡預算，也不是無限續租理由。A3 維持 HOLD，不為此阻塞 G2。本研究分支依原優先序轉入 [R18-G2 唯讀負例定位](../R18/G2_ENTRY.md)；先追既有 R12 負 Y 29 工件，不能把 R13 選件當修復。只有另核合法原路徑並核准新專用預算後，才可另行考慮數值運行。
