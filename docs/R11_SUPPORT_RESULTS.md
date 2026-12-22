# R11 · 指定深度的局部外形支撐

**Dot 技術覆核，通過限定候選條件，保留預設。** [事前協議](R11_SUPPORT_PROTOCOL.md) f8f6787 · [39 筆、摘要與分項](results_reuse/r11_support.json)。沿用原三個 flat 實體，未見條件限孔位、軸向與銷尺寸組合。全程使用同一組權重。R8 C 的含偏心間隙 .09 格用於兩臂。

|半深 1 格，要求 .75 格徑厚|原引導 A|局部支撐 B|B 相對 A 改動網格|
|---|---:|---:|---:|
|R8 回歸|0/6|6/6|6|
|負 X 新孔位|4/6|6/6|4|
|長軸轉 Y|6/6|6/6|0|
|合計|10/18|18/18|10|

A 18 件均符合原中央驗收，六件回歸網格摘要與 R8 相同。比較表採獨立垂直剖面的共同深度尺。B 的水平截面檢查亦全部相符，最薄件約 .848 格。兩臂各 9 件先確認銷衝突再重算。B 最壞偏心餘量 .893 mm，與 A 全組最低值相同。中心對有效孔的 MAE 最大增幅 0 mm，最大絕對體積變化 1.357%，中心外半徑最大變化 .253 格，最大場查詢位移 .3125 格。非全表面位移上界。

- 新條件只實際救回 29 號負 X 的兩件。17 號負 X 原已合格，仍因取樣餘量額外補材，體積分別變動 .486% 與 .512%。Y 向未出現待修薄壁，不能推論該方向修復成功。
- 17 號 .81 禁止位移在 z=−1 拒絕，接觸預算一次為未知，兩者未發布網格。半深 .5 通過且未補材。18 對原生平均時間 A/B 為 103.37/108.92 ms，峰值 34532/34384 KiB，平均產物 370272/371784 bytes。固定順序單次計時。
- 原生 [支撐與驗證](../native/runtime/section_wall.hpp) 依有效橢圓半徑加最低壁厚及 .125 格餘量，在 128 方位檢查原實體沿深度端點與格面，按 1/16 格向內探測，將位移需求衰減到鄰近格柱。只取較小場值以補材。原有中央、拓撲、量規及接觸檢查保留，另驗 17 層各 128 射線。僅是離散診斷，未驗連續厚度、動態或製造公差。無世界寫入。
- 接續先驗原本會失守的 Y 向及不同方向組合。對照現有 B 與先驗厚度再決定是否補材的方法，目標是減少原已合格件的多餘變形。不得以粗場直接否決細場。新組先登記；尚不接入 Studio。

## 重現

原機資料 workspace/phase3/support-dotgbk0z，約 15 MiB。依既有 CPU SDK 及模型建置，隔離輸出。預設建置不接受 half_depth，研究版限 adaptive、original_first 與 .125–1.5 格。未覆寫 build/ed；重編版本摘要不同，R7–R10 的釘選舊版請保留。

```bash
for variant in r11-default r11; do
  enabled=OFF
  if [ "$variant" = r11 ]; then enabled=ON; fi
  cmake -S native -B "build/$variant" -DGENESIS_RUNTIME=ON -DGENESIS_DEPTH_STUDY="$enabled" -DORT_ROOT="$PWD/workspace/onnxruntime-linux-x64-1.20.1" -DCMAKE_BUILD_TYPE=Release
  cmake --build "build/$variant" --target genesis-sections -j3
done
(ulimit -v 4194304 && OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 PYTHONPATH=.:scripts timeout 300 .venv/bin/python -B scripts/study_support.py)
bash scripts/test.sh tests/test_support_study.py tests/test_depth_study.py tests/test_mouth_study.py tests/test_offset_study.py tests/test_sections.py
```

20 項回歸通過，含預設拒收、三項非法半深、保存結果重評與錯誤狀態攔截。拒收測試於生成前結束，未增加實驗組。
