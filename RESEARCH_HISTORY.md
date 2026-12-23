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
