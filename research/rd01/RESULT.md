# RD01 — pinned receipt recovery admission

**裁決：ENGINEERING PASS（封存資料准入，非通用恢復／策略採納）。** 僅一次，未再執行物理。預登 `00080969a8777e59d8197e35e2445752bc140587`；候選凍結 `32efc8b06e7f83f19b52ad2a758fc6fa15060a87`。原始 RLC01 輸入 [758ed9f 原件](https://github.com/Yojui-Zhang/GENESIS/blob/758ed9f1c6cc9d768658174a42e28381eb090d9b/research/i2_recycled_lifecycle/originals/actual.log)，128091B、SHA-256 `4e6b5aa92ea6e64b57b87e6fe1e1637abbf0df200c7a9b24d592b07967a62cb4`，唯讀，未重複備份該檔。

## 實際驗證
- 三個獨立方向／實作審查，凍結前語義及邊界反審 PASS。真實外層、預檢、audit、捕捉均 exit0；兩份 boundary receipt；未匯入 world 或重播。
- 102 JSON／7 mount；16 封存提交、37 本人提議與回條；32 個私有快取切點吻合（22 無提議，10 有史，4 步實際 BIRTH）。新身分 C 首 INIT=born=5，D 兩次終端與移除後八個墓碑切點均吻合。這些分母有依賴，不相加為獨立樣本。
- early t4：本人 BIRTH 前池量1，實際 UNMATCHED 回條池量0、餘8。由本人來源及截至切點的私史恢復快取1；在解析 t5 原件前推出 BIRTH。現存 t5 A/B 都 BIRTH。錯置快取0反事實推導 H；清空快取 null 同樣推導 BIRTH，故成功行動本身不足以證明私史恢復正確或記憶必要。反事實未作物理實驗。
- 固定負控如下，使用同一語義函數而非摘要錯誤：

| 投影 | 實際裁決 |
|---|---|
| A 快取改為結算池0 | REJECT_SOURCE |
| A 快取改 null | REJECT_LOST |
| C.born 改4 | REJECT_BORN |
| D 墓碑移除 | REJECT_TOMBSTONE |
| A t3 來源及等價副本遮去 | UNKNOWN_SOURCE |

4/4 指定拒因、1/1 缺證未知封閉；unverified 空、skipped 空。late t8 後仍 UNKNOWN。這是已知原件的工程性防錯驗證，不是盲測。

## 費用／收據
單 CPU、AS 512MiB、NPROC0、FSIZE512KiB、CORE0，no dump、socket/child denied、來源/輸入 RO。外層 0.260517329s，稽核 0.03156163s、RSS12160KiB。六份新原件 1916B 邏輯、28672B 分配含目錄，未超限。audit.log SHA-256 `a5d69b9ff7bf103cf195e1ab4992feabe537974a1466932e747ec6d55ebf1c90`。完整收據獨立後續備份於 originals/。無新世界更新、感知費或虛擬資源扣除。

## 採納及下一步
保留窄語義規則：只以合法的提議**來源**回條取得快取，矛盾／缺證不准入；出生首包與登錄時間、退役墓碑需一致。程式限定既定 RLC01 layout，不提升通用恢復、跨程序活權限、主觀意識、記憶策略優勢、First Mind/First Genesis 正式門檻。下一輪轉向真正可改變決策的局部認知學習缺口，或等 02 的共享世界需求後最小接縫試驗；不以新 checkpoint 框架追求形式覆蓋。AL-1.4、各 HOLD、main 不變。

兩名獨立原件審查者均 PASS：一方核對來源、分母與各 hash；另一方核對資源邊界、完整 exit/時序、所有負控／未知與收件限制。主控另核對完整 t4→t5 事件順序及結果。未重跑。
