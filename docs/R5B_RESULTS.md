# WP-D／R5b · 靜止訓練世代的兩個檔案能否一起恢復？

**裁決：單機 CPU、已停止寫入、已在封包外記錄可信世代的條件下，`last.pt`+`best.pt` 可成套還原，效果與直接複製兩檔相同。** 三個自然訓練與一個另列的人工控制都能通過既有 codec loader。只還原 `last.pt` 仍可開啟已完成的訓練，但不會重新產生缺少的最佳檔。這不是任意時間點續訓、全體自然最佳權重、抗斷電或整個 R5 驗收。

[事前協議](R5B_PROTOCOL.md) commit `87f40a0`、SHA-256 `c39ab2ebea7816d03c3135e0248e353769ad7052f7cbb86562d187a40ce0b73e`。[完整逐臂／故障報告](results_reuse/r5b.json) 26,254 bytes，SHA-256 `0083f7118352ec29aae41af8a54c738fe6f201edfe6e2a28a6e3401505e9d503`，與 `workspace/reuse/r5b.oXOXihhi/study/report.json` 逐位元一致。16 個來源檔摘要按實驗時版本核對；權重、逐筆日誌與私有合成資料不入 Git。

## 三臂與必要負例

同一份新 32³ 資料（2 train、1 val），原非 flow CPU 訓練器、每 epoch 一次更新，三個預定新種子。每個靜止來源先由控制器讀兩原件的固定角色、長度、內容摘要，從封包外固定世代 `H`。直接複製兩件、R5a 只恢復 `last.pt`、R5b 成套恢復在同一來源配對。子分片 65,536 bytes；身份回執不等於能認證未知來源。

|來源|best epoch／last epoch|第 1 → 2 epoch 驗證損失|可由此支持的解讀|
|---|---:|---:|---|
|自然 53|2／2|1.477606 → 1.416064|第 2 輪有改善|
|自然 71|2／2|1.659660 → 1.556680|第 2 輪有改善|
|自然 89|2／2|1.473610 → 1.427679|第 2 輪有改善|
|人工控制 53|1／2|1.477606 → 1.477606|只在複本將下一步 learning rate 從 .00105 調為 0，原訓練器因嚴格 `<` 保留上一輪最佳檔|

- 自然較早最佳 **0／3**，不據此宣稱自然情況不會發生，也不把控制當第 4 個初始化。人工控制的 RNG 與游標前進，但權重相同；它證明的是保存不同角色與 epoch，不是較早權重有不同預測或自然訓練曾退步。
- 四個來源的直接複製和成套還原都完整：兩角色位元等於原件，[原 `load_codec`](../genesis_lite/gre/layers/forms.py) 的 24 個參數張量（31,323 個係數）及固定輸入的 32³ 輸出逐值相同，最大差 0。只還原 `last.pt` 的四個來源在已達 horizon 時，原 `--resume` 正常返回、做 0 次更新；其後讀 `best.pt` 一律 `FileNotFoundError`。不代表所有有後續更新的續訓一定無法重新寫出最佳檔，也不宣稱已跑整套 shape suite。
- pack／restore 各驗十類拒絕：缺 `last` 或 `best`、損毀、換入另一個合法世代、外部錨錯、目的既有空／非空目錄或連結、兩件之間或公開前的受控錯誤。20／20 未暴露半套成品、原件及舊目的保留。Linux 同檔案系統以不覆寫的原子目錄發布；未測實際殺程序、掉電、跨機或有其他寫入者同時更新來源的情況。
- 單機 CPU 親和力 2，數值子程序 1 緒，外層 38.84 s（研究 36.79 s）；單程序峰值 636,900 KiB，父／子峰值相加的保守上界 1,102,452 KiB；整個正式資料夾含外層記錄 **16,351,678 bytes**，在 240 s／4 GiB／128 MiB 內。43 個本階段單測與 22 個單檔回歸合計 65 項通過，非全庫回歸。

[選用工具](../genesis_lite/checkpoint_generation.py)的 `pack/restore` 用法與必需的外部可信錨見協議。只有要建立**新的獨立機次**時，才用[研究入口](../scripts/study_checkpoint_generation.py)；`NEW_DEST` 必須不存在，舊結果與原訓練器不變：

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 CUDA_VISIBLE_DEVICES='' timeout 240 .venv/bin/python -B -m scripts.study_checkpoint_generation "$NEW_DEST"
bash scripts/test.sh tests/test_checkpoint_generation.py tests/test_checkpoint_shards.py tests/test_checkpoint.py
```

## 階段反方審查

Gemini AGY 收到匿名摘要後指出：自然三例和人工控制都沒有真正不同的兩套權重。三名 Dot 以原件、原 loader、歷史分數及人工控制的資料流核對。**採納**此界線：不同最佳世代導致不同預測、活源一致性及斷電耐受仍未驗，不能宣稱解決。**不採納**「因此連儲存保真也無法判定」：四個固定來源均已獨立比對原子發布、兩角色完整位元、外部世代錨及下游讀取。功能可在這些條件收束，不在舊確認資料上挑選另一個較漂亮的種子。有需要再用獨立保留且確知權重分歧的世代評價模型選擇；缺失時仍用可信的雙檔直接複製作回退。
