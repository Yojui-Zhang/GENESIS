# GENESIS 研發計畫

[AL-1.1](docs/ARCHITECTURE_LOCK.md) 為唯一架構，執行順序依 §7 核准裁決。功能結構引導有向稀疏幾何，物質構成決定分層材質，攝影機透過物理光照觀測同一世界。先完成 G2，依 §6 驗收後再推進其餘能力。需求與終局情境見 [MAB-1.1](docs/REQUIREMENTS.md)。

## 當前工作 · G2 WP-C

[B11 精度](docs/G2_SHEET_DETAIL.md) 已通過分項確認。[B12 合法集](docs/G2_LINK_TRAINING.md) 已補齊，整件無增益，權重不升級。[B13–B17](docs/G2_LINK_AUDIT.md) 固定觀測換弧未過門檻。[B18–B22](docs/G2_DENSITY.md) 單件條件重掃跨批改善連通，但未通過原分量保留。[B23–B25](docs/G2_DENSITY.md) 局部補充射線保留原量測。幾何鄰接會錯接獨立薄片，來源索引僅供離線診斷。[B26–B28](docs/G2_DENSITY.md) 同平面同法線選出 37 次對應，19 次投影在鄰面外，18 次方向不符，全數保留原網格。[B29–B31](docs/G2_DENSITY.md) 無共邊繞序衝突，25/37 在投影凸包外，僅 8/37 具三點支撐，停止以現有補點直接擴展片域。[B32–B33](docs/G2_DENSITY.md) CPU 單片 QEF 通過靜態分項確認，20 件三種子雙向平均誤差降 15.68% 與 22.58%。[B34–B36](docs/G2_DENSITY.md) 六次 F5 退步僅見於重採樣，另有固定點越界。原生格鎖及閉合剛體掃掠通過分項驗證。[B37–B38](docs/G2_DENSITY.md) 開放層線性掃掠通過 300 次受控檢查。維持預設，先驗雙層形變與窄時間窗碰撞，再做外部隔離對照。

| 目標 | 交付 | 驗收 |
|---|---|---|
| 分清折返、接縫與獨立薄片 | 原生解碼、受控反例、表面與材質區域對應 | 相同交點能按可信條件切換，錯誤預測不得強制合併部件 |
| 判斷條件學習能否改善未見物件 | [有向拓撲實驗紀錄](docs/G2_LINK_AUDIT.md) 的最新協議、可重現報告與負例 | 按預登記門檻比較，逐種子檢查合格、退步、拒絕、代價與失敗原因。未通過保留原基準 |
| 保留後續外觀、物理與編輯能力 | 穩定部件 ID、靜止表面、鎖區及版本證據 | [W1–W3](docs/P0_WEARABLES_PROTOCOL.md) 分項驗收，未驗證能力不授權 |

## 按需查閱

- [開發流程與任務範例](CONTRIBUTING.md) · [建置與操作](README.md) · [訓練環境](TRAINING.md)
- [表面](docs/P0_SURFACE.md) · [深度](docs/P0_DEPTH.md) · [分層與文字](docs/P0_LAYERS_PROTOCOL.md) · [服裝資料](docs/GARMENT_DATA.md) · [穿模](docs/CONTACT.md) · [配件](docs/OUTFIT.md)
- [歷史規劃](https://github.com/Yojui-Zhang/GENESIS/blob/ffa68a4/PROJECT_PLAN.md) 與 [v0.9 基線](BASELINE_AUDIT.md) 供追溯。
