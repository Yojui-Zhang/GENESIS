# G2 E＋D 首輪 · 表徵解析度

依 [AL-1.1 §8](ARCHITECTURE_LOCK.md)，本輪為 R 軌開發診斷。目標為定位已知形狀的損失，保留 G2、W1–3 及發布限制。

## 事前固定

- E0 以 0244ba7 [Studio](STUDIO.md) 的 check-bxJ6rYRh 七筆紀錄及兩條種子 17 生成為基準，凍結輸入、權重、執行檔、產物與 B41 摘要。新目錄重播，初始人偶、轉頭、換色及環形網格須逐位元一致，拒絕與未知仍須各自成立。事件 ID 及計時可變。
- E1 以既有 Household form_data 全部 36 件 val 正規化網格，沿 manifest 順序，禁用 test/unseen。對每件同一批 float32 三角形使用原生 genesis-crossings encode --directed，固定 64 格對照 32、128 格。單 CPU 工作序列，108 次，每次原生限 60 秒，整輪量測上限 15 分鐘、輸出預算 2 GiB。無訓練、無模型替換。編解碼為確定性處理，雙向各取 8192 點、取樣種子 123，八個固定離軸視角。Studio 依原順序檢視，禁止只留最佳案例。
- Q 報輪廓 IoU、雙向表面距離及分量與 Euler 同時相符數，D 報 F@0.25%、F@0.5%（分母為參考最長邊）、法線角。S 依現有 mesh_metrics 靜態封閉、方向、面積、體積、CGAL 自交與非流形檢查。拒絕、無效、未知分開且品質得分計零，距離與角度只比共同有效對。保留每件 payload、耗時、峰值 RSS。靜態檢查不授予世界提交資格，動態、間距及功能未測。
- 128 格相對 64 格需全分母平均 F@0.25% 嚴格改善、原有效與拓撲相符各零流失、無新增未知才保留為細節參考。另報原相符集逐件品質退步。任何流失保留 64 對照並歸因，禁止全域升級。僅改取樣密度，無法據此推論等成本增益或神經生成泛化。

## E0–E1 結果

```bash
bash scripts/test_studio.sh --e0
timeout 900 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python scripts/study_ed.py workspace/ed/repeat
bash scripts/studio.sh --study workspace/ed/e1/scores.json
```

第二行為重測，需新目錄。第三行直接讀本機交付結果，亦可從 Studio 的「E1 重建對照」選 scores.json。選物件後切換格數可保留同一相機，線框和旋轉操作沿用 Studio。可追加 `--capture 新目錄` 擷取首件三種格數。所有來源與衍生網格僅留本機。

E0 以 configs/studio_e0.sha256 核對 50 份基準檔，隔離 Xvfb 重播 check-9L5rY81Z 七筆操作符合預期，保留三個版本。E1 的 workspace/ed/e1/scores.json 摘要為 `22c2e25f6adb7857004e36a68547cc064e81f5203b7576e8a711cfcd42f2020c`。108 份網格及對應交點檔逐一重驗摘要，108 份靜態有效，無拒絕、無效或未知。每列分母 36。

| 格數 | 分量及 Euler 皆符 | F@0.25% | F@0.5% | 輪廓 IoU | 平均法線角 | 平均交點檔 KiB | 原生平均牆鐘 ms | 原生峰值 KiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 32 | 12 | .7696 | .8658 | .9049 | 14.26° | 24.8 | 34.7 | 13220 |
| 64 | 17 | .9276 | .9784 | .9711 | 7.32° | 104.6 | 81.8 | 20464 |
| 128 | 22 | .9940 | .9997 | .9911 | 3.91° | 427.4 | 284.5 | 50096 |

128 格新增 6 件相符，流失 1 件。原相符組 F@0.25% 無退步。00997 圓墩在 64 格為一件、Euler 2，128 格多出獨立 16 面小片，總 Euler 4。小片面積佔比約 5.09×10⁻⁸，輪廓 IoU .9991 仍漏判。32 格也有 16 面小片但位置不同。成因未定位，保留原網格與負例，不刪小件。兩項拓撲摘要相符仍不足以證明結構等價。**128 未過零流失條件，保留 64 對照**。原生耗時不含離線評分。已知資料重建無法代表開放生成。

## E2a 事前固定 · 生成造型與精修分離

固定 E0 物件模型、20 步 Heun、CPU 兩執行緒、512 三視圖、strict。文字依序為 `round ring with a central hole`、`solid sphere`、`tall vertical cylinder`、`flat horizontal disk`，種子 17/29/43，每個條件配對零次與最多八次精修。24 次，每次限 30 秒，總計 5 分鐘、256 MiB，禁重試挑樣。僅量測最低形狀必要條件。必須靜態通過、單一封閉正向分量，環 Euler 0，其他 Euler 2。球最長軸 / 最短軸 ≤1.2，柱高 / 最大水平跨度 ≥1.5，盤高 / 最大水平跨度 ≤0.5。拒絕及未知計零。若八次相對零次命中數沒有提高或有原命中流失，不宣稱精修改善全域造型。記錄同種子不同提示的網格摘要、實際接受輪數、失敗及成本。禁止把必要條件當作完整語意命中或 G2 驗收。

## E2a 結果與決策

`timeout 300 .venv/bin/python scripts/study_shape.py workspace/ed/shape-repeat` 可用新目錄重測。交付結果 workspace/ed/e2a/scores.json 的 SHA-256 為 `c5e16c57c0daeee312a527cef6a84bace1584bd3300a60e993002a809386bd2d`。已逐一核對 24 筆 report.json 與 mesh.obj 摘要。每件保留三視圖，例如 workspace/ed/e2a/sphere-17-8/view_0000.png。相同文字、種子與精修預算可由 Studio 獨立物件模式重現。

| 文字 | 零次命中 | 最多八次命中 | 各種子實際接受次數 | 精修後觀察 |
|---|---:|---:|---|---|
| round ring with a central hole | 0/3 | 3/3 | 3、3、3 | 單分量，Euler 0，種子 17 與 Studio 原網格一致 |
| solid sphere | 0/3 | 0/3 | 3、3、3 | 軸比約 1.63，三份網格摘要相同 |
| tall vertical cylinder | 0/3 | 0/3 | 3、3、3 | Z 高與水平跨度比約 1.206，三份網格摘要相同 |
| flat horizontal disk | 0/3 | 0/3 | 3、4、6 | 高寬比 0.796–0.816 |

24 次皆通過原生靜態檢查，拒絕、未知皆 0。平均執行時間從 219.1 增至 257.3 ms。12 組中 3 組改善、0 組流失，僅能支持環形任務的必要條件改善。零次時每個提示均有三個不同網格摘要。精修後球與柱各自變成一個摘要，不能單憑摘要判斷其他物件的視覺多樣性。

下一個受控問題為 E2b。native/runtime/inference.cpp 的 conditions.onnx 從文字產生 coarse、fine、critic，第一輪往 coarse 移動，往後在窄帶靠近 fine。先固定相同輸入，分離第一輪、窄帶更新與候選選擇，定位比例偏差及種子差異消失的時點。此為待驗假設。禁止依四題名稱新增手工生成模板。未更換預設、未投入長訓或宣告正式升級。

回歸執行 `bash scripts/test.sh tests/test_study_ed.py tests/test_directed_native.py tests/test_outfit_rig.py tests/test_contact_native.py`，68 passed。Studio 首件高腳椅三檔畫面保留於 workspace/ed/screens/，破壞副本網格摘要時視窗拒絕顯示，未產生截圖。E0 沙箱首次 X11 連線失敗，隔離 Xvfb 重試成功。
