# R18-G2 預登記｜定位 R12 負 Y、29 號新生成保形退步

**目前唯一授權：第一階段唯讀原件、盲於同伴歸因的獨立紙面定位。** [R17-P 回條](../R17/CONTROL_REVIEW.md)將實體量測證據列 UNKNOWN，並未否決 A3 的科學可能性，也未判定其額度耗盡。主控不續開認知優先窗口；依[原排程的 G2 返程](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/PROJECT_PLAN.md#L34-L46)與 [AL-1.3 §6](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/ARCHITECTURE_LOCK.md#L135-L147)、[§9.4](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/ARCHITECTURE_LOCK.md#L196-L198)回同件幾何。A3、A4、G4/G5 具身試驗及 Studio 升級仍未放行。

## 單一問題與凍結依據

**問題：** 在有效軸、請求、量尺與原 A 基準不變時，既有路徑中的哪一層最早出現有據差異，能說明「同件深度判準通過」卻「新生成保形未過」？**不把找到差異等同已證明原因，更不把選回 A 記為修好了 C。**

| 固定項 | 可查版本與邊界 |
|---|---|
| 負例／資產 | R12 已揭示負 Y、seed 29、1.26 格銷，A 對 C。以 [R12 事前規格](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/R12_SELECTIVE_PROTOCOL.md#L3-L7)及[凍結 74 筆表](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/results_reuse/r12_selective.json) blob `cc889c2e27ff8af65e80d02e403d5c7ee6a85d2b` 為準；不換模型、種子、基準、request、尺度、身份、鎖區、拓撲或有效軸 |
| 差異與量尺 | [已發布 R12 結果](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/R12_SELECTIVE_RESULTS.md#L17-L31)：A 體積 .151701、C .140637；成對差 7.294% 超出既定 5%，原件已足厚卻未全數保留。A 與 C 的引導歷程不同，不能把已知差異描述為已交付原件被刪料；沿用獨立量深、中心誤差、偏心安全、原有拒絕與 UNKNOWN，不換尺或分母 |
| 合格原件零退步 | [R13 選件與新生成分列](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/R13_REPAIR_RESULTS.md#L5-L16)、[凍結 R13 表](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/results_reuse/r13_repair.json) blob `57bdf34fc2e5e0c367393e00e56383c0d2e37030`。R12 的 A 足厚 9 件及 R13 原合格 11/11 分屬原組，不合併計分；KEEP 僅表示保留同收據，REPLACE 僅引用既有候選，不能宣稱原位修復或新生成過 5% |
| 同件回歸對照 | 另保留 [R6 同件六列及控制](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/docs/results_reuse/r6_live.json) blob `63f37e0fdcfb2840fbd4dd1a65827a8f53b930dc` 的既有身分、目標與已驗模擬結果。各表按本身的工件身分對齊；不得以同一 seed、同族、另一網格或 G3 外觀冒充同一原件，R6 並非本輪物理量具 |

## 歸因盲審、可否決條件及交付

R12 失敗標籤早已公開，**不是盲於關鍵結果或新增未見組**。N 與 Q 各自先以固定來源寫出第一個可定位層、直接證據、最強替代解釋和可使其不成立的證據；互不閱讀本輪對方的定位稿。I 收齊兩份後依序對照，不能從別人的結案代寫獨立分析。三份均是原件追溯，不建立新執行批次。

1. **先核同件對齊。** 請求／源件／生成器、軸與格距、量規、鎖區及預算有任何無法證明可比之處，先記缺項；不能因名稱相似就推出因果。
2. **定位最早可見差異。** 區分 A 原引導、C 未補材實體的首次量測、觸發與否、引導區／位移、最終幾何、離線量尺與選件層。給出原始檔與欄位，區分「兩路不同」「與末端差異相容」「足以排除替代解釋」。如只能定位到兩個快照之間，就交該區間，不猜根因。
3. **用反例否決。** 若輸入身份或量尺不同，不能歸因為幾何；若只換輸出選件，不能算生成改善；若保形改進伴隨已合格件退步、鎖區漂移、拓撲／接觸安全退步、非法提交或未知變肯定，不能升級。固定的 5% 與其餘安全線不因本案而修訂。
4. **停止與持續條件。** 每處只交一份紙面盤點及一次交叉反駁，主控回一份「可定位至何層／未能定位／第一個缺件」。缺合法原路徑、來源不全、對照不等價或需新運算才能區分時，即交缺口，不重跑、不下載、不擴樣。書面可定位亦僅能另行提議實作／數值驗證，不放行修復、實體觀測或後續域。

**本階段新增實驗、編測、訓練、GPU、外部付費、產出新網格或修改程式的授權／額度都是零。** 各處可以核對文件與 Git 固定引用。正式或新增數值運行須另外核實原資產與可重現的合法原路徑、盲審分工、獨立新預算與可否決門檻，由主控明確另裁；不能沿用 R12 舊命令或借 R16／A3 剩額。未取得新外部量測不妨礙本包查 G2，但也不打開 A3 或認知接受門檻。
