# v0.10.0 工程交接

- 日期：2026-12-15（Asia/Taipei）。父程式 v0.9.0，父規格 MAB-1.1。核准範圍：G2 幾何生成／多次精修；所有 HARD 與 PRINCIPLE 保留。當時的 `AGENTS.md` 規格現存於 [MAB-1.1](REQUIREMENTS.md)，不用實驗數據重寫；`BASELINE_AUDIT.md` 原樣保存，描述父基線。
- M/G/R：M1、M2 終局保留；此次直接對應 G2、R02、R03、R04、R05、R09、R11–R15。世界規則與生成幾何不固化物種拓撲，但目前僅靜態 visual 定義。G1/G3/G4/G5 沿用接口，未宣稱完成。
- 改動：新增 `genesis_lite/gre/{field,data,model,training,observe,learned,evaluation,importer,integration,cli}.py`、`tests/test_gre.py`、`scripts/geometry_*`；主 CLI lazy dispatch、package version、geometry extras；README、品質與教師紀錄。既有世界 schema/physics/render/cinema/material 代碼不改寫。原 v0.9 AGENTS/README 保存於 docs/history。
- ADR-GEO-010：dense SDF + 3D codec + latent flow + spatial_anchor 作可替換 METHOD；在高解析度/薄結構瓶頸時轉 sparse/adaptive 3D 表示或自研。三維 geometry steps 和 refinement iterations 獨立。ADR-GEO-011：參考深度與 learned critic 分開實驗；depth hull 強對照；不將已知深度重建當成開放造物。ADR-GEO-012：新模型輸出只提交靜態 visual mesh，不捏造 rig 或 collision；整合需 G4 檢查。ADR-GEO-013：保留外部教師 OBJ 蒸餾與合法 provenance；無模型權重內附。各 ADR 均為 METHOD，非 HARD。
- 驗證：README 完整命令，`python -m pytest -q -rs`；51 passed / 3 skipped 原版，69 passed / 3 skipped 新版；C++17 Release 建置、CLI 生成及註冊世界通過。外部 teacher、GPU、MuJoCo、Mitsuba 未實測；未做真正超擬真。`QUALITY_v0.10.0.md` 和原始 JSON 為實測結果，不得選圖掩蓋失敗。CPU 記憶體只是 soft budget，未做峰值/完整 GPU 測量。大型 refiner dataset cache 暫需分片，dense SDF 為 TEMP/候選研究表示，不限制終局。
- 下一步：先解決 anchor text refiner 0/20 accept 和生成形狀殘缺（尤其環、花瓶與生物），以真實教師和多尺度空間表示改進。G2 尚未過品質 gate。必要時替換 critic/表示，禁止降低 M1/G2，保持既有 G3/G4/G5，待核准後再進下一工作組。
- 回退：父 `GENESIS_Lite_v0.9.0.zip` 未覆寫；global conditioning 在 v0.10 中僅是實驗對照；生成與修正獨立 checkpoint，匹配 SHA。不要將實驗舊權重永久維護為產品相容路線。
