# WP-D／R5a · 單一檢查點的離線分片與恢復

**裁決：** 一台 CPU、同一組合成資料、三個初始化種子，在 epoch 邊界，各以兩種分片粒度重建原來的 `last.pt`；六個配對設定都能以未改的訓練器繼續，下一個更新與未中斷對照完全相同。這是**單檔儲存／恢復**功能通過；不是六個獨立訓練樣本，不是整個 R5 通過，也不是模型品質或正式部署驗收。

[事前協議](R5A_PROTOCOL.md)（`aac4bb0`，SHA-256 `5aced2b5c026d276e7e7821053ab1d93f39c75c556e7646b31ccd102aa04fb02`）在第一次研究取樣前提交。來源版本、資料摘要和逐欄檢查在[不可覆寫的原始 JSON](results_reuse/r5a.json)，12,250 bytes，SHA-256 `9afe17dfcbb0eb0e7b18d7fd8873589c98eb9eb44977711de2efecf2db0dbff7`，與 `workspace/reuse/r5a.VHm0jeuP/study/report.json` 逐位元相同。訓練權重與合成資料留在原工作區，不打入 Git。

## 配對及成本

同一份 32³ 合成欄位（2 train、1 val；不含外部資產）。原 [train_forms](../scripts/train_forms.py) 非 flow codec，CPU、width 16、batch 2，每 epoch 一次更新。各種子連跑兩個 epoch 作對照，另在第 1 個 epoch 停止。每一份 413,760-byte 停止檔各用 **4,096 bytes → 102 片**及 **65,536 bytes → 7 片**封存至新目錄。來源摘要由原件另取，重組後先逐位元核對，再以 `--resume` 跑第 2 個 epoch。

| 種子 | 狀態相同／配對數 | 下一更新 train loss | 下一更新 val loss |
|---:|---:|---:|---:|
| 17 | 2／2 | 1.5381777287 | 1.5036907196 |
| 29 | 2／2 | 1.5497597456 | 1.4934091568 |
| 43 | 2／2 | 1.4104675055 | 1.3738092184 |

- **還原判據：** 逐一核對三份原件、兩種完整 manifest、片名／順序、大小、位元內容和摘要。續訓後以原始受控檔、逐欄遞迴比對模型／資料設定、模型參數、epoch、steps、驗證最佳分數、優化器、學習率、Python 與 Torch CPU RNG；另兩欄 `average` 和 `gpu_rng` 均為 `None`，不算作已驗的 EMA 或 CUDA。11 欄逐值相同；下一步的 train、val、驗證 metrics 均相同，最大數值差為 0。計時及最後寫出的容器位元布局不作訓練語意比較。
- **拒絕判據：** [新測試](../tests/test_checkpoint_shards.py)與[原單檔寫入測試](../tests/test_checkpoint.py)共 22 項通過。包括缺片、亂序／重名、不合法名稱、版本、長度／預算、摘要或內容錯誤、連結、已有目的及受控發布前的例外。未完整收據不被承認，已存在的合法檔保留；僅在完整驗明後公開還原檔。不是所有可能故障都已測過。
- **資源與範圍：** 全程 CPU 親和力上限 2、每個順序子程序數值庫 1 緒。含啟動 54.64 s（研究內層 52.91 s）；外層所見單程序峰值 636,016 KiB。父、子峰值相加的保守上界 1,062,564 KiB，不是實測同時總和。包含正式 JSON 與外層計時共 9,503,918 bytes，分別在 180 s／4 GiB／128 MiB 上限內。未量測吞吐或證明省記憶體。另行唯讀複核既有檔案、逐片及實際續訓 checkpoint／日誌，未重新跑確認種子。

## 反方審查、邊界與下一步

Gemini AGY 僅收到去識別化摘要；三名 Dot 對照原始紀錄、故障注入位置及消費端入口，將意見與實測分開。

- **採納邊界：** 只證明此單機 CPU、同一資料、epoch 邊界的下一個更新。Python 例外會執行清理，不能替代作業系統強制終止或硬體掉電。強制中斷可能留下沒有公開收據的孤片；不承諾自動清除。不同訓練順序、跨機／跨裝置、分散式張量、GPU／EMA、原生部署與品質都沒有因此成立。
- **不合併變因：** 把強制中斷與不同資料排程同時改掉，無法辨別是儲存還是訓練游標造成差異；這些若要驗證，須另立對照。另有訓練器的步級恢復證據，不移植成這個 codec 的實測。對 R4y，混合既有偏差幅度可測成本敏感度，卻不會增加區分隱藏共因的觀測量；一份收據的自比對不能代替另一主機的獨立執行。
- **可驗證的下一缺口：** [原訓練器](../scripts/train_forms.py) 只在驗證改善時單獨寫 `best.pt`。`last.pt` 裡的 `best` 是數值，不是過去最佳權重；[下一階段的真實入口](../scripts/train_shape_suite.sh) 讀的是 `codec/best.pt`。本輪不能從「恢復了 last」推導「恢復完整訓練世代」。優先以直接複製兩檔為對照，另預登記離線、靜止的 last+best 整代保存／還原；不改訓練器、不聲稱斷電或跨裝置安全。舊訓練／單檔方案照常可用。

[分片工具](../genesis_lite/checkpoint_shards.py)是選用的 Linux 本機介面，pack／restore 都使用新目的地，restore 需可信原件摘要。[研究入口](../scripts/study_checkpoint_shards.py)僅供新獨立機次，不覆寫舊結果、不據本次結果調參：

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 CUDA_VISIBLE_DEVICES='' timeout 180 .venv/bin/python -B -m scripts.study_checkpoint_shards "$NEW_DEST"
bash scripts/test.sh tests/test_checkpoint_shards.py tests/test_checkpoint.py
```
