# R12 · 先量測再補材

**Dot 技術覆核，整體未過，維持預設。** [預登記](R12_SELECTIVE_PROTOCOL.md) d030440 · [74 筆結果](results_reuse/r12_selective.json)。正負 Y 定向壓力試驗依 R10 三個實體篩選，無跨族泛化結論。

|共同半深 1 格、徑厚 .75 格|A 原引導|B R11|C 先量測|
|---|---:|---:|---:|
|原正 X|0/6|6/6|6/6|
|原負 X|4/6|6/6|6/6|
|正 Y|2/6|6/6|6/6|
|負 Y|3/6|6/6|6/6|
|合計|9/24|24/24|24/24|
|保留 A 已足厚網格|9/9|4/9|8/9|
|平均生成 ms|102.05|109.20|137.06|
|最高峰值 KiB|34564|34304|34816|
|平均產物 bytes|371118|372855|376936|

A 的 24 件符合原中央條件，表中另用 17 層、128 方位離線垂直切面量深。正 Y 四件、負 Y 三件首次對照的最薄方位分別在 90°、270°，均由 B、C 修復。A/B 回歸摘要全符。B/C 發布件均通過獨立量深，三臂最低偏心額外裕度均 .893 mm。中心 MAE 最大增幅 0 mm。零位移拒絕、單次預算未知，均未補材重試或出網格。無連續厚度、強度或世界准入結論。

## 兩個否決條件來自同一件

負 Y、29、1.26 格銷。固定孔位與擴孔後有效半軸 [1.352897,3]。

- A 在銷衝突擴孔後已啟動舊外形引導，改動 49 柱、最大查詢位移 1 格，離線最薄 1.540 格。體積 .151701。
- C 從未補材實體重新評估，中央厚度 .850，但 z=−1 首次量得 .742876。觸發局部支撐，改動 24 柱、最大位移 .375 格，最薄 .793667，網格與 B 相同，體積 .140637。
- C 相對 A 體積少 7.294%，外形中央最大徑差 .995 格。未保留全部合格網格且超出 5% 門檻。其餘 23 對體積差最高 1.654%。差異包含兩套引導對原實體的不同修改，不代表交付後刪除既有材料。不能事後換基線。

C 共 16 次確認不足後補材，24 次原實體推理，共享同一請求內的原場及接觸預算。C 相對 B 多保留四件，但平均耗時增加約 25.5%，計時僅單次固定順序。R12 未顯示全面替代 B 的理由。

## 下一步與重現

優先比較以既有合格網格為不可變起點的修復路徑。修復任務先驗原件，足厚即保留；新生成任務另行量化未補材原形與材料代價。兩者分列，既有 5% 門檻保留。鎖定本例作回歸，另留條件確認。暫不升級 Studio。

原機 workspace/phase3/selective-1q0xju_9，約 28 MiB。原生研究版限定 half_depth 加 measure_first=true，須啟用 guide。下列研究程式會保存完整結果後因 retention、quality 未過退出 1。若其他錯誤退出須另查。24 項回歸通過，含固定負例、錯誤證據、未知重試和無效參數。

```bash
cmake -S native -B build/r12 -DGENESIS_RUNTIME=ON -DGENESIS_DEPTH_STUDY=ON -DORT_ROOT="$PWD/workspace/onnxruntime-linux-x64-1.20.1" -DCMAKE_BUILD_TYPE=Release
cmake --build build/r12 --target genesis-sections -j3
(ulimit -v 4194304 && OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 PYTHONPATH=.:scripts timeout 300 .venv/bin/python -B scripts/study_selective.py)
# R11 建置條件見 R11_SUPPORT_RESULTS.md
bash scripts/test.sh tests/test_selective_study.py tests/test_support_study.py tests/test_depth_study.py tests/test_mouth_study.py tests/test_offset_study.py tests/test_sections.py
```
