# R16–R18 主控覆核與採用範圍

2026-12-23 · Codex。基準 main d6e7b59。核對遠端分支、原始碼、摘要與封存輸出，不啟動研究、訓練、預檢或任何提交者程式。以[暫停交接](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/HANDOFF_PAUSE_20261223.md)為操作邊界。[唯一排程](../../PROJECT_PLAN.md)已取代原派工。

## 分支與判決

| 交件 | 可採用部分 | 不進正式執行的原因 |
|---|---|---|
| [N 88ea780](https://github.com/Yojui-Zhang/GENESIS/blob/88ea780c276fae36d14fd0189813eb1fa4a197b7/docs/R16/N/RETURN.md) | [純 C++ 判定](https://github.com/Yojui-Zhang/GENESIS/blob/88ea780c276fae36d14fd0189813eb1fa4a197b7/native/runtime/r16_clearance.hpp) 可作保守基準，資料矛盾與未覆蓋分開處理 | 外部輸入的覆蓋旗標無法自證。內層函式依賴已驗輸入，不能直接暴露給產品 |
| [Q c0d5873](https://github.com/Yojui-Zhang/GENESIS/blob/c0d587312f78c793401a3885f010ae26b9b7c45c/docs/R16/Q/RETURN.md) | [精確包絡](https://github.com/Yojui-Zhang/GENESIS/blob/c0d587312f78c793401a3885f010ae26b9b7c45c/scripts/r16_oracle.py) 可分離資訊不足與保守估計造成的棄答 | 依賴完整截面、有界誤差、全域單位斜率上界。真實薄壁和遮擋未證 |
| [I 7770fca](https://github.com/Yojui-Zhang/GENESIS/blob/7770fcabd2a02a06d05e5247b40db9886237559c/docs/R16/I/RETURN.md) | [逐列驗證](https://github.com/Yojui-Zhang/GENESIS/blob/7770fcabd2a02a06d05e5247b40db9886237559c/scripts/r16_review.py) 可重用版本、ID、成本及輸出攔截思路 | 同一保守規則的一致性與獨立物理真值是兩件事。不可把對照用容量或 ID 給個體 |
| [主控 21a7607](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R16/CONTROL_REVIEW.md) | 收下 R16 限定結果、R17 來源與期限反證、R18 負例定位 | 保留該分支與部署記錄原貌，不把其整段歷史及舊實驗程式併入 main |
| [R18-D 67b405b](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/docs/R18/D/STATIC_RETURN.md) | 保存靜態量尺、風險清單及拒絕準入的證據 | [守門器](https://github.com/Yojui-Zhang/GENESIS/blob/67b405bdeec40368fce3b66c03506060849555ec/scripts/r18d/guard.py) 在匯入前無條件退出。不能移除停止行來取得執行權 |

## 本次獨立核對

- 三處與控制分支均可追溯至 d6e7b59。直接讀取各 RETURN 提交的 Git 物件，依 docs/R16/各處/SEAL.md 中逐檔清單重算 SHA-256，N 8、Q 9、I 6 全相符。三份 binding.tsv 按 ID 比對 expected、actual、reused，10 類相同，不表示理由文字或實作完全一致。
- 對 [I 的封存輸出](https://github.com/Yojui-Zhang/GENESIS/blob/7770fcabd2a02a06d05e5247b40db9886237559c/docs/R16/I/replay.json)，核對 Q 輸入摘要，cases_cross 每列加 LF 後重建的摘要同時等於 n_sha256 及 q_sha256。重計 2 PASS、2 FAIL、5 UNKNOWN、3 REJECT。這是檔案驗證，未重跑程式。精確判定中 3 PASS、2 FAIL、3 歧義、1 缺覆蓋、3 非法；只有 q10 在可判定的五例中被保守法漏掉。
- 手核 q10，三讀數 1045、1145、1245 nm，步距 100，誤差 10。末讀數下界 1235 依斜率限制往前最多減 200，故全域下界至少 1035，線性剖面可取等。固定法下界 1045−10−50=985，對 1000 nm 目標只能棄答。反例 q03 三筆均 1030，平坦可過，兩點間下降 50 再回升也合法且不過。只收緊算法無法消除這種歧義。
- [R17](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R17/CONTROL_REVIEW.md) 的期限問題成立。N 接受 through 端點，Q 排除 until 端點。恢復後若要互通，先證明時鐘、可讀時刻、端點換算及溢位行為，無法對齊就拒絕重用。10/10 合成綁定不能解除此限制。

## 何者會改變後續方向

[R18-G2-P](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R18/CONTROL_REVIEW.md) 是目前最接近造物瓶頸的證據。由兩份封存細面體積重算 1−0.14063679840983467/0.15170121244324158 = 7.29356%，超出原 5%。支撐分流後粗場已有 Y 向差異，但跨度不能換算成體積。R13 選回 A 保留為回退。

先前 [F02](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R18/deployment/F02.md) 只證非幾何隔離正控，[P01](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R18/deployment/P01.md) 在建立前停止。恢復審查後仍需證明首動前可信隔離、單核、全樹 512 MiB、全部新寫入 8 MiB、含交接回收 30 秒及原件量尺一致。只有另行通過原[診斷契約](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R18/DIAGNOSTIC_ENTRY.md)才談 A/C。若粗面已超線優先檢視上游支撐與抽面，若粗面未超線則查粗到細的放大，量尺不可比就保留 UNKNOWN。均不宣稱唯一根因。

維持 AL-1.3、M1/M2 與正式順序。[G5 運行時符號](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/G5_RUNTIME_SYMBOL_REVIEW.md)僅列待驗。沒有因暫停或受阻而新增替代研究、啟動 R19 或放行合併。文件可依 Git 反向提交回退，回退文件不重開任何授權。
