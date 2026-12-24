# GENESIS 歷史實驗與復原索引

當期工作只依 [PROJECT_PLAN](PROJECT_PLAN.md)。[清理前完整索引](https://github.com/Yojui-Zhang/GENESIS/blob/01b9a78042f589e6f6c670e18693bbf95e049ae7/RESEARCH_HISTORY.md)保留歷次排程、種子、負例及恢復點。查研究依據見[來源與取捨](docs/SOURCES.md)。

| 問題 | 回查入口 |
|---|---|
| R16–18 採納及停止範圍 | [主控覆核](docs/R16/FINAL_REVIEW.md) · [A3 證據缺口](docs/A3_SOURCE_REVIEW.md) |
| R6–13 實際閉環與造型偏差 | [R6](docs/R6_LIVE_RESULTS.md) · [R12](docs/R12_SELECTIVE_RESULTS.md) · [R13 回退](docs/R13_REPAIR_RESULTS.md) |
| R0–5 重用、記憶與資源 | [重用](docs/REUSE.md) · [R4z](docs/R4Z_RESULTS.md) · [R5f](docs/R5F_RESULTS.md) |
| G2 E＋D、Demo、WP-C | [E2l–E5](docs/G2_SECTIONS.md) · [Studio](docs/STUDIO.md) · [B41 負例](docs/G2_DENSITY.md) · 原暫停點 `b76ac37` |
| v0.10 舊基準 | [品質報告](docs/QUALITY_v0.10.0.md) · [更早基線](BASELINE_AUDIT.md) |

## 只取需要的原件

清理前版本 `archive/pre-cleanup-01b9a78` 指向 `01b9a78042f589e6f6c670e18693bbf95e049ae7`。移出 docs/results_v0.10 全目錄及 results_reuse 下 R4p–x、R4z 與 R4y/z 工作站逐筆報告。R4y 本機報告仍供校準讀取。舊協議中的相對路徑以當時版本解讀。

```bash
git fetch origin tag archive/pre-cleanup-01b9a78
git diff --name-only --diff-filter=D archive/pre-cleanup-01b9a78 8a04641
git show archive/pre-cleanup-01b9a78:docs/results_reuse/r4p.json | less
```

## 按需查閱

- [開發流程與任務範例](CONTRIBUTING.md) · [建置與操作](README.md) · [訓練環境](TRAINING.md)
- [表面](docs/P0_SURFACE.md) · [深度](docs/P0_DEPTH.md) · [分層與文字](docs/P0_LAYERS_PROTOCOL.md) · [服裝資料](docs/GARMENT_DATA.md) · [穿模](docs/CONTACT.md) · [配件](docs/OUTFIT.md)
- [歷史規劃](https://github.com/Yojui-Zhang/GENESIS/blob/ffa68a4/PROJECT_PLAN.md) 與 [v0.9 基線](BASELINE_AUDIT.md) 供追溯。

## 2026-12-24 主控覆核 · Codex

公開主線 082cc9a → [Dot 交回 87a959d](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/docs/HANDOFF_PAUSE_20261224.md)，135 提交、227 檔。只有兩個既有文件改動，其餘是研究新增檔。整支留作不可變回查點，不併入主線：舊交班狀態衝突、凍結試件與大型逐筆資料沒有部署依賴。來源記錄見 [SOURCES](docs/SOURCES.md)。

| 範圍 | 採納與拒絕 |
|---|---|
| M05、M06、C01、R01 | 保留可辨與不可辨配對、撤回、喚醒成本、反思負控。中央同史無法分辨，簡單對照可勝或打平，不升策略 |
| L01–07 | 接受限定觀測適應與查證價值。L03 重播未完。L04–06 不證優於解析。L07 僅重用強對照數學，不採 NL |
| E01–03、O01–09、V01–02 | 保留跨程序私史、唯一提交、分支及受限承諾工程證據。O05 未進量測、O08 SKIP 合約失敗。V02 六條生命線 6/12 履約、10/18 價值，外授目標不證自發目標 |
| S01、G01、GP、K01 | S01 前置止、G01 50/54 執行、GP P3 7/21 人工執行且未讀真 NPY。K01 只證名義座標與歧義，不擴成 K02 |

**獨立核算範圍**　依 [14 臂順序](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/scripts/l07_tank_study.py#L29) 對[公開摘要](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/docs/I1_L07_RESULTS.json)各 run 的 metrics_ADC.all.mae 等權平均。8 個不同 run，239656 有標、5112 缺標。FA 1.034036、E18 0.894041、NL 0.955677 ADC，Passive 三 run 的 NL−E18 為 0.10011305，超過 0.1。核對原 predictor 與凍版 688cc32 相同。其餘為文件與程式抽查，未接觸原始持出、未驗私有收據、未重跑封存實驗。

**主控工程收件**　[DelayedResidual](native/world/delayed_residual.hpp) 抽取自 [E18](https://github.com/Yojui-Zhang/GENESIS/blob/87a959db24014b1d8c3824930cd9634ce737d6e7/tests/i1_l07_predictor.cpp)。每個私有流各一實例，呼叫者須提供合法時序的 16 維有界特徵、正規化錨與固定父偏移。當拍讀數只修正兩拍前的預測，缺測即過期；兩種誤差平均與加權嶺迴歸只在有效回報時更新。未載入父權重、原始量測或凍結執行檔。不是部署或原始成績重現。

獨立人工測試 128 拍，以所有可用歷史逐拍批次最小平方重算，容許絕對差 1e−10，更新數須相同。另驗重複、跳步、非有限及越界輸入拒絕後可接續。物件靜態上限 4096 bytes，不計暫存、外部特徵及父模型。96 項相關測試通過。重現用 `OPENBLAS_NUM_THREADS=1 bash scripts/test.sh tests/test_delayed_residual.py tests/test_local_recheck.py tests/test_attribute_memory.py tests/test_bounded_votes.py tests/test_vote_budget.py tests/test_world_history_durability.py tests/test_cross_calibration.py`。回退只需撤回此元件提交，保留文獻與收件裁決。

**多速率回饋**　c761e7d 以兩拍前切點判定，採樣區間 [15,15] 可同時晚於切點 0、10，在 20、30 兩次報到竟更新兩次。現按單流、單預測跨度保存上次採用的採樣時間上界，僅嚴格晚於上界才再學。原例更新一次。時間界限重疊即使實為新樣本也會跳過，須另計覆蓋率。偽造或以記錄時間取代採樣時間仍無法識別。固定跨度直接預測需要各自的父預測，不能據此推論已學會多步行動選擇。

重現沿用上列七檔，99 項通過。種子 1224，1、2、10 拍各 128 步與批次解一致（絕對容差 1e−10），含缺測。另驗回報重複、重疊、倒序、同值新樣本及失敗後重試。下三角緊密儲存後，本機兩拍物件 3280 → 2072 bytes，十拍 3480 bytes，各實例分計，不含工作區。未使用真實資料或變更正式驗收。

**目標時間與到達時間**　ce82574 的十拍負例在切點 0 發出，100 收到 [1,1]、最晚可用 100，舊版學一次。現於發出時指定 [91,100]，該例更新零次。研究介面 TimedOrigin 必填同時基 Window，原切點 < first ≤ last。採樣區間須整段落在閉窗內；OutsideTarget 如缺測過期，不改權重。Result.prediction 是當拍新預測，scored_prediction 僅於 Applied 提供過去實際發出的預測，避免用已學到答案的權重回算成績。窗口寬度須事前依任務決定，仍須獨立證明時基及採樣界限。比較策略須同步報告涵蓋率及共同可評樣本，不能靠挑窗提升分數。

同七檔重現 99 項通過。另在時序測試內對 1、2、10 拍各 128 步，每三拍一次讓量測下界提早一單位越窗，逐拍預測、更新數與直接省去該回報的對照一致，原預測核對一致。兩拍物件 2104 bytes、十拍 3640 bytes，增加 16 bytes／待配對槽。不涉及真實資料及主評。回退此變更時同步撤回新版時序測試，保留舊版錯配負例。
