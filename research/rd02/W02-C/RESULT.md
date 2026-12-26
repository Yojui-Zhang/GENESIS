# W02-C — 實測成本重用及長時／物理最佳化裁決

**EVIDENCE REUSE / DEFER additional standalone run and physics optimization.** 不是長時/尺度/生命週期通過。依中央48a3abe及bec3394806949f5a84c3360c0ad01642de1ba567，先取既有 A/D 真實成本。唯一決策：當前 solver 是否已成重大運行瓶頸、需否開另一段純長度測試；有無更具實質決策價值的續行（E）。本包0新solver/0新執行，不重跑封存研究，不變更正式架構/權威。

## Pinned evidence and comparison
[A original result/receipts 312a23f](https://github.com/Yojui-Zhang/GENESIS/blob/312a23f4809e92e7d9c2e2c6fee1c72f3e336614/research/rd02/W02-A/RESULT.md)；[B 20c5f82](https://github.com/Yojui-Zhang/GENESIS/blob/20c5f82873d5dc23f71af68ca458696b75cf9299/research/rd02/W02-B/RESULT.md)；[D e05a7fe](https://github.com/Yojui-Zhang/GENESIS/blob/e05a7fe1501c1628e1342e43419512bf99febde9/research/rd02/W02-D/RESULT.md)。每次唯一實際執行、兩位獨立 raw reviews，中央已收 A/B，D 逐項送中央。本表由 raw 已稽核分項，非重新執行或跨環境 benchmark。

| 實測 | A: 24 roots×4拍×4個體 | D: 4 roots×3拍×2個體 |
|---|---:|---:|
| 實際 solver/物件steps | 96 / 384 | 12 / 24 |
| Outer wall ms | 954 | 705 |
| Worker wall ms | 789.240 | 509.818 |
| Solver ms | 197.936625 | 20.871277 |
| Projection ms (含 INIT) | 126.005363 | 13.353617 |
| Admission ms | 未獨立量測 | 1.922678 |
| Ledger ms | 4.079600 | .590689 |
| Settlement ms | .411403 | .087337 |
| 已分類合計 ms | 328.432991 | 36.825598 |
| Outer 未分類≈ms | 625.567009 | 668.174402 |
| Solver / outer wall | 20.7% | 3.0% |
| Worker RSS KiB | 34432 | 35184 |
| Originals logical / allocated bytes | 330810 / 352256 | 54280 / 77824 |

108 個實際 solver calls 是兩個不同小場景的觀測，不是一次長程世界，無速度提升／scale 比較結論。D admit 含八個 live rejection 快照/比較，不等於正常 gate 純成本。未分類包含啟動、proposal、copy、序列化、IO、核對等，計時口徑不同；outer RSS unavailable，不能用下段程序 RSS 代替。B另有384真原件正例+2496 copy-only diagnostics、outer.873s worker RSS16964KiB、0新solver，不把離線驗證時間加入物理速度或算長世界；E 可能含真實連續決策接縫，將依其預登另測，不借B重跑。

## Disposition
Codex 00:17 唯讀 C 裁決重用 A/D、DEFER；獨立兩 Dot D 原件反審支持限縮成本收件。實際均未超 25s、512MiB 或輸出1MiB，沒有測得 solver 成為重大瓶頸，**不啟動 solver 最佳化**。A 短4拍及 D 短3拍提供守恆/拒絕/真世界選項，不具代表性長時生命週期或大規模推論能力。持續世界容量、自然出生/死亡/回收、01 實際消費、長時資源壓力 UNKNOWN。若後續真實運行出現明確硬限制超越且 solver 為主要成本，才預登同結果、同收據等價優化；不得變更真實性以換速度。現在另做32拍靜止長跑沒有比 E「已有真回條仍有完整下一決策窗口」更實質採納價值；故 DEFER standalone 長跑，而非聲稱長跑通過。後續 E independent research/push，所有源封案，main/RD01/shared/HOLD 不動。
