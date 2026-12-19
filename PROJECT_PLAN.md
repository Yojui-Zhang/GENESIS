# GENESIS 研發計畫

[AL-1.1](docs/ARCHITECTURE_LOCK.md) 為唯一架構，執行順序依 §7–8 核准裁決。功能結構引導有向稀疏幾何，物質構成決定分層材質，攝影機透過物理光照觀測同一世界。先完成 G2，依 §6 驗收後再推進其餘能力。需求與終局情境見 [MAB-1.1](docs/REQUIREMENTS.md)。

## 目前執行 · G2 E＋D

發起人已核准功能引導生成與短週期對照。[E0–E1](docs/G2_ED.md) 已完成。128 格精度改善但流失一件拓撲，保留 64 對照。接續 E2a 全域造型與精修診斷。B41 保留原門檻，暫不展開 B42。以下為歷史暫插任務。

## P0-PoC · GENESIS Studio v0.1 暫插任務

發起人授權暫停於 P0-C / WP-C `b76ac37`。不變更 AL-1.1 或任何正式門檻。B38 重播與 B39–40 合成通過，[B41 未通過](docs/G2_DENSITY.md)，無執行中實驗。保留 workspace/p20、p22、p25 原報告、B33 20 件 × 17/29/43、失敗與摘要、原模型及未升級的基準。B41 近接與未知歸因保留。之後仍按 AL-1.1 完成 P0-C 至 G，逐域達標才驗共享。

本次以既有 p3/v1/deploy 服裝世界及 production-wtjButX4/deploy 物件診斷，查驗文字→原生生成→驗證→提交或拒絕→互動觀察與局部操作。只做 E1 整合。12 邏輯 CPU、31 GiB RAM，使用 Qt5 與 OpenGL，單次一個推理程序、2 執行緒、每次 120 秒、額外磁碟 1 GiB、最多 30 次生成或修訂請求、總時限 45 分鐘（自 23:25 台北時間起）。不訓練、不下載權重。至少一條真實生成、可重現操作、版本保護、拒絕與未知、截圖及紀錄。非阻斷項留待評閱，達標即停。

[Studio v0.1 操作與完整證據](docs/STUDIO.md) 已交付，執行 `bash scripts/studio.sh`。兩條條件生成、換色、轉頭、四對碰撞拒絕、重開與限額未知通過 PoC 檢查。17 次生成或編輯，33 項相關回歸通過。服裝為程序人偶加生成衣物，24³ 物件只做靜態診斷，稀疏 QEF、動態布料和自主世界未驗。評閱後轉入 E＋D。

## 暫停中的 G2 WP-C

[B11 精度](docs/G2_SHEET_DETAIL.md) 已通過分項確認。[B12 合法集](docs/G2_LINK_TRAINING.md) 已補齊，整件無增益，權重不升級。[B13–B17](docs/G2_LINK_AUDIT.md) 固定觀測換弧未過門檻。[B18–B22](docs/G2_DENSITY.md) 單件條件重掃跨批改善連通，但未通過原分量保留。[B23–B25](docs/G2_DENSITY.md) 局部補充射線保留原量測。幾何鄰接會錯接獨立薄片，來源索引僅供離線診斷。[B26–B28](docs/G2_DENSITY.md) 同平面同法線選出 37 次對應，19 次投影在鄰面外，18 次方向不符，全數保留原網格。[B29–B31](docs/G2_DENSITY.md) 無共邊繞序衝突，25/37 在投影凸包外，僅 8/37 具三點支撐，停止以現有補點直接擴展片域。[B32–B33](docs/G2_DENSITY.md) CPU 單片 QEF 通過靜態分項確認，20 件三種子雙向平均誤差降 15.68% 與 22.58%。[B34–B36](docs/G2_DENSITY.md) 六次 F5 退步僅見於重採樣，另有固定點越界。原生格鎖及閉合剛體掃掠通過分項驗證。[B37–B38](docs/G2_DENSITY.md) 開放層線性掃掠通過 300 次受控檢查。B39–40 合成通過，B41 未通過，維持預設。

| 目標 | 交付 | 驗收 |
|---|---|---|
| 分清折返、接縫與獨立薄片 | 原生解碼、受控反例、表面與材質區域對應 | 相同交點能按可信條件切換，錯誤預測不得強制合併部件 |
| 判斷條件學習能否改善未見物件 | [有向拓撲實驗紀錄](docs/G2_LINK_AUDIT.md) 的最新協議、可重現報告與負例 | 按預登記門檻比較，逐種子檢查合格、退步、拒絕、代價與失敗原因。未通過保留原基準 |
| 保留後續外觀、物理與編輯能力 | 穩定部件 ID、靜止表面、鎖區及版本證據 | [W1–W3](docs/P0_WEARABLES_PROTOCOL.md) 分項驗收，未驗證能力不授權 |

## 按需查閱

- [開發流程與任務範例](CONTRIBUTING.md) · [建置與操作](README.md) · [訓練環境](TRAINING.md)
- [表面](docs/P0_SURFACE.md) · [深度](docs/P0_DEPTH.md) · [分層與文字](docs/P0_LAYERS_PROTOCOL.md) · [服裝資料](docs/GARMENT_DATA.md) · [穿模](docs/CONTACT.md) · [配件](docs/OUTFIT.md)
- [歷史規劃](https://github.com/Yojui-Zhang/GENESIS/blob/ffa68a4/PROJECT_PLAN.md) 與 [v0.9 基線](BASELINE_AUDIT.md) 供追溯。
