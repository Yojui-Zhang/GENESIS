# R16 主控裁決｜有限觀測與安全間隙

2026-12-23 · 原生 Dot 主控 · 狀態：**接納限定條件下的公開工程驗證；不升級。**

**結論。** 在整段截面完整、全域斜率上界及絕對誤差界都由外部保證、尺度與讀取權限均有效的解析工控中，固定區間法比一律棄答多作出有據的正、負判定。它沒有測出真實零件是否安全。當覆蓋、時效或量測來源不明時，本裁決不准重用或提交任何物理判定。M1、M2、A3、學習與自主意識均未因此通過。

## 證據與復原點

三處從同一[公開契約](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/R16/DISPATCH.md)出發；N、Q 先各自封版，I 才讀兩邊。下表是 Git 永久指標，不是浮動的分支名稱。控制著錄以已公開 rollup `717c131f9bed3f58eea670c3859270f51fd8963a` 為父，不含各處實驗歷史和本機限定分支。

| 順序 | 鎖定證據 | 收件 |
|---|---|---|
| 1 · Q 獨立見證 | [首封](https://github.com/Yojui-Zhang/GENESIS/blob/2f851c82885a8dc897cc17abe9b2a0fbbfd9604e/docs/R16/Q/SEAL.md)、[精確包絡與反例](https://github.com/Yojui-Zhang/GENESIS/blob/2d16a8a76cfa3a2ac51c000e78f933ecd22cdb37/docs/R16/Q/PROOF.md)、[S2 綁定](https://github.com/Yojui-Zhang/GENESIS/blob/5d46a57bc835a55c24f16c6b0c909c26dd5c5761/docs/R16/Q/binding.tsv) | [Q 回條 c0d5873](https://github.com/Yojui-Zhang/GENESIS/blob/c0d587312f78c793401a3885f010ae26b9b7c45c/docs/R16/Q/RETURN.md) |
| 2 · N 原生／輸入隔離 | [首封](https://github.com/Yojui-Zhang/GENESIS/blob/cace864b93fdb7b8dbd7a118e87fe79b7be972c9/docs/R16/N/SEAL.md)、[純計量實作](https://github.com/Yojui-Zhang/GENESIS/blob/fdcbf125eed12a11029c0cd9a1e5fec2096114f7/native/runtime/r16_clearance.hpp)、[S2 綁定](https://github.com/Yojui-Zhang/GENESIS/blob/c4b570585974bbdb9f978cae1bbfe7e8f6c74fba/docs/R16/N/binding.tsv) | [N 回條 88ea780](https://github.com/Yojui-Zhang/GENESIS/blob/88ea780c276fae36d14fd0189813eb1fa4a197b7/docs/R16/N/RETURN.md) |
| 3 · I 獨立重播 | [首封](https://github.com/Yojui-Zhang/GENESIS/blob/0b5618d0c7150160a5cda4594824938a77c79d86/docs/R16/I/SEAL.md)、[跨程式結果](https://github.com/Yojui-Zhang/GENESIS/blob/f8263e3eb4d165f42de84777d063aaa1fc35a0ae/docs/R16/I/replay.json)、[綁定與負控](https://github.com/Yojui-Zhang/GENESIS/blob/f8263e3eb4d165f42de84777d063aaa1fc35a0ae/docs/R16/I/binding_replay.json) | [I 回條 7770fca](https://github.com/Yojui-Zhang/GENESIS/blob/7770fcabd2a02a06d05e5247b40db9886237559c/docs/R16/I/RETURN.md) |

| 觀測範圍 | 已核結果 | 不能據此聲稱 |
|---|---|---|
| R6 過往 6 件（不是感測輸入） | Q 以有理數重建固定探針 6/6，5 達要求、1 不達。六件皆有正自由間隙；只因沒碰到就判合格會猜中 5 件並錯放 1 件 | 不能從「未碰觸」推出要求的間隙，也不能把網格裁判當感測器 |
| N 自有工控 | N S0 6/6；S1 自有 17/17，3 PASS、4 FAIL、6 UNKNOWN、4 REJECT。16 種非法列及 8 種整批原子失敗符合預期 | 不與 Q 的 12 列相加當成獨立樣本 |
| N、Q、I 對同一批 Q 解析輸入 | I 重算 8 個 N、9 個 Q 首封檔案摘要。重建 N、Q，12/12 逐位元及 ID 對應一致：2 有據 PASS、2 有據 FAIL、5 UNKNOWN、3 REJECT。觀測到的無據確定、非法接受、ID 不一致皆 0；一律棄答的有據確定數為 0 | 可辨性不等於涵蓋率或泛化。解析列沒有碰觸量，不計算碰觸命中率 |
| 可辨與不可辨 | q03：同一合法讀數可有安全及不安全剖面。q10：精確下界 1035 nm 可有據通過，固定保守下界 985 nm 只能棄答。精確裁判共 3 PASS、2 FAIL、3 合法且真正模糊、1 無覆蓋、3 非法 | 不把 q10 追認成 N 的成功，也不事後放寬門檻 |
| 合成綁定、權限與成本 | I 各自逐位元重播兩份 S2 表，再按共同 10 類核對 10/10。原件、旁觀變更、改目標均可用舊區間；改目標要重算（PASS→FAIL）。六類失效與他人讀取不沿用。9/9 獨立錯綁／竄改／缺件／成本等負控攔截 | N 額外 5 例、Q 額外 3 例不計成共同案例；未得到真實身分、時鐘或校準保證 |

## 反駁與記名裁決

1. **「12/12 一致就能回接實物」：不採。** 兩份實作可能共同依賴失真的前提。取樣點間若容許陡峭凹口，全部讀數可不變而安全性相反；這是對外推的反例，不是宣稱本批已出現錯放。先追溯完整截面、斜率、物理尺度及誤差的獨立來源，再考慮部署，優先於只收緊 q10。
2. **「10/10 綁定一致表示期限可以互換」：不採。** N 的 `through` 包含最後一個時刻，Q 的 `until` 不包含終點。兩套模擬皆按各自時段作對，舊契約未定共同時鐘、tick 或端點轉換；不能將不同區間事後當成同一實物時戳。若把 Q 的排除終點直接當作 N 的包含終點，可能過期仍重用；反向可能提早棄用。**跨實作期限交換 HOLD。** 這不是 S1 失敗，也不改封版。需另版共同契約；缺時基／精度／端點或無法證明可無損轉換時，一律不重用。
2a. **「重算新目標的內部夾具可直接當產品入口」：不採。** [N 的合成守衛](https://github.com/Yojui-Zhang/GENESIS/blob/c4b570585974bbdb9f978cae1bbfe7e8f6c74fba/docs/R16/N/binding_fixture.cpp#L38-L45)主動拒絕不合法半徑／間隙；[Q 的 assess](https://github.com/Yojui-Zhang/GENESIS/blob/5d46a57bc835a55c24f16c6b0c909c26dd5c5761/docs/R16/Q/binding_check.py#L39-L51)是受控的綁定夾具，重算時預期目標已驗證，沒有自行檢查任意負值。靜態查證不是在已凍結共同案例觀測到錯放；產品入口的前置驗證與輸入來源仍須另定。
3. **審查來源。** 三個原生 Dot（GPT-6.2 Astra／Max）分任 N、Q、I，主控依上述證據裁決。AGY 能辨識已登入狀態及配額，但模型清單查詢逾時；另一條 Gemini CLI 0.20.0 路徑使用 API key 模式，無法核實訂閱已涵蓋費用，因此未呼叫、未改設定。**本輪沒有 Gemini 模型意見**，不可列為贊成、反對或獨立科學證據。
4. **帳目及界線。** 部門保守計費／預留上限分別為 N 180 秒／44 MiB、Q 60 秒／38 MiB、I 230 秒／48 MiB（合計上限 470 秒／130 MiB，非實際運算總時長）。各自限額不可移轉，無 GPU、重訓、付費推理、世界寫入或正式升級。程序與實際執行時間見逐處回條，不重複跑分。

**下一步：** 只批准[來源追溯與時間契約的紙面包 R17-P](../R17/PAPER_ENTRY.md)。不把模擬結果當實物證據，不另開第二條認知研究線。研究提交保存在獨立控制分支；main、三份部門首封及回條不動。
