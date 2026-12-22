# R13 · 既有合格網格優先

**Dot 技術覆核，限定選件通過。** [事前協議](R13_REPAIR_PROTOCOL.md) a33fe8b · [決策與新生成逐件資料](results_reuse/r13_repair.json)。保留 R12 未過裁決、原模型與預設建置。這是原生唯讀診斷，REPLACE 只引用另一件已生成的候選，不修改原件或世界，不保證頂點、部件或綁骨能移轉。

## 兩種問題分開評分

|條件|保留 A|選用 C|最終量深與偏心安全|替換最大絕對體積差|
|---|---:|---:|---:|---:|
|R12 已揭示回歸|9|15|24/24|1.654%|
|新孔位 [.62,.31]|0|6|6/6|見下列合計|
|新孔位 [−.23,−.93]|2|4|6/6|見下列合計|
|新條件合計|2|10|12/12|1.103%|

- 11/11 原已足厚件保留同一收據，25 件替換均維持有效軸，中央有效孔 MAE 最大增幅 0 mm。最終最薄採樣值，回歸 .770 格、新組 .801 格。原生水平切面與獨立垂直剖面相符，沿用 R8 偏心 .03 格及名義間隙 .06 格、半深 1 格、最低厚度 .75 格。共 17 層 × 128 方位。僅三原實體的同族條件，不能推論連續厚度、傾斜或跨族表現。
- 獨立看從頭生成的 C，回歸 24/24 深度安全，但相對 A 保形僅 23/24；新組兩項均 12/12。R12 負 Y 29 號 1.26 格銷，A 已合格，本輪直接保留；C 相對 A 仍差 7.294%。沒有改善該件生成結果。
- 平均選件耗時（含啟動、不含生成），回歸 KEEP 63.9 ms、REPLACE 103.6 ms，新組 63.1、105.1 ms。只測單機固定順序。為獨立比較，兩組均備有 C。未實測延後生成的端到端加速。
- 摘要錯配、異件、損壞網格拒絕；缺候選 NEEDS_REPAIR、耗盡預算 UNVERIFIED，均不返回選件。原件合格且候選不存在仍 KEEP。26 項回歸通過。

## 執行邊界

[原生入口](../native/runtime/section_repair.hpp) 僅於 GENESIS_DEPTH_STUDY 啟用。研究呼叫者須從可信紀錄取得 manifest 及生成收據 SHA-256，摘要不提供作者認證。固定輸入為未指定深度的本機原生 A，及可選的同條件 measure_first C。驗收據、場、量規、網格摘要，重測拓撲、自交、銷淨空與量規接觸，兩件共用 triangle_tests 預算。僅測得深度壁厚不足才讀替換件，核對條件、有效軸、體積及中央誤差。無法確認則不選件。結果 selected 指向收據摘要，後續使用前仍需重驗。沒有接入 Studio 或世界提交者。

```bash
build/r13/runtime/genesis-sections --repair "$manifest_sha256" 1 80000000 "$original_dir" "$original_seal" "$candidate_dir" "$candidate_seal"
```

最後兩參數可省。選件回傳 0，無選件 3，輸入或查核例外 1。新組原機產物 workspace/phase3/repair-a33fe8b，約 9.6 MiB。重現需原 R12 本機資料及原模型。另建目錄，勿重用已有路徑。

```bash
cmake -S native -B build/r13 -DGENESIS_RUNTIME=ON -DGENESIS_DEPTH_STUDY=ON -DORT_ROOT="$PWD/workspace/onnxruntime-linux-x64-1.20.1" -DCMAKE_BUILD_TYPE=Release
cmake --build build/r13 --target genesis-sections -j3
out=$(mktemp -d workspace/phase3/repair-XXXXXXXX)
(ulimit -v 4194304 && OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 PYTHONPATH=.:scripts timeout 300 .venv/bin/python -B scripts/study_repair.py "$out/new" workspace/phase3/selective-1q0xju_9)
bash scripts/test.sh tests/test_repair_study.py tests/test_selective_study.py tests/test_support_study.py tests/test_depth_study.py tests/test_mouth_study.py tests/test_offset_study.py tests/test_sections.py
```

## 下一步

結束此次同族修復歸因，暫停擴充套筒尺寸掃描。依研發計畫後續順序轉向 G1 未見語句對照，沿用 G2 原生結果分開評分意圖解析、功能結果及不支援工況的拒絕。R12 保形負例留作新生成回歸。WF3b 材料仍須獨立收斂證據。
