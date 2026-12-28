# I1 · 巡行中的本人運動回饋（TEMP / OFFLINE）

## 執行前約定

決策問題：現有 Timeline 是否能在持續活動中逐拍提供本人回饋，且讓既有原生 HorizonResidual<1> 改善下一步運動預測？不重開資源世界。單 CPU、90 秒、暫存 8 MiB，單次配對，僅工程錯誤允許修復。無 DB、外部資料、正式派送或策略寫入。

- 使用現有 ArticulatedPhysics 與 builtin sphere，單一動態物件，起點 (0,0,0.5)，預設重力、摩擦、速度、耗能和步長。AgentState.patrol 於 x=±0.6 間巡行，其他軸固定為目標 y=0、z=0.5。共 1200 步（20 秒），不中途重置。每 60 步快照。不造新物理法則。避免既有多體 decide 直接讀取他體位置的問題。
- 觀測臂與未連接臂逐步核對世界摘要，任一偏離即停。每步先送本人 x 速度 v 與上次命令 u，均限 ±1 m/s。收到預測後才讓 Timeline 前進。下一拍真實 v 更新上一筆並產生新預測。最後只結算。序號只用於檢查，不給模型時鐘、路點、位置、其他物件、物理參數或新命令。公開的是離線研究紀錄，不代表正式個體取得權限。
- 以 (v+1)/2 正規化，錨點為當前速度，特徵 1、v、u、(u−v)/2，其餘補零。對照保持當前速度、沿用上次命令。全程及命令變號步分列下一步速度 MAE（m/s）。至少兩次變號且兩組均嚴格勝兩簡則才值得另做獨立驗證，否則停此預測器應用，不改場景或時長。單軌跡非獨立樣本。這是指定巡行，沒有自主選擇需求、取食或因果收益主張。

## 2026-12-29 · 工程收件，預測方法不升級

預定 fe4e518。配對執行 10.81 秒，峰值 RSS 46684 KiB（不含編譯）。1200 次預測及回饋結清，兩條 Timeline 的 World JSON 摘要逐步相同。這只驗本次單體巡行下的被動讀取，沒有證明外部授權、重啟、即時派送或多人隔離。

| 下一拍速度 MAE，m/s | 原生殘差模型 | 保持當前速度 | 沿用上次命令 |
|---|---:|---:|---:|
| 全程 1200 | 0.003892 | **0.002808** | 0.304290 |
| 命令變號 4 | 0.165176 | **0.165083** | 0.289760 |

較強簡則勝出。轉向樣本少，無顯著性主張。預測時下一次命令尚未發出，不能據此歸因於長期記憶不足。停止此配置，不增加步數或調參。保留先預測後回饋的接點。下一題若評估「本人已選動作的後果」，必須先取得本拍已決定、尚未施力的命令，不得把結果列的 next_command 回填為特徵。

[摘要](result.json) · [原始 CSV 壓縮檔](trace.csv.gz) · [完整性與負控](../../tests/test_i1_motion.py)。列 t 記錄決策前已存在的速度和舊命令、先發預測、後續速度及命令、後續世界摘要。觀測值與命令用 m/s。命令變號只用於事後分組。每次執行用全新目錄，失敗的部分檔案不可當完成結果。

從倉庫根目錄執行（Linux、GCC C++17、專案 Python 環境，CPU 0 可用）：

```bash
set -eC
unset PYTHONPATH
d=$(mktemp -d)
echo "$d"
g++ -std=c++17 -Wall -Wextra -Werror -O2 research/i1_motion/forecast.cpp -o "$d/forecast"
(ulimit -f 8192; OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout 90 taskset -c 0 .venv/bin/python -B -m research.i1_motion.patrol "$d/forecast" "$d/trace.csv" > "$d/result.json")
cat "$d/result.json"
```

只核既有原件與串流，不重跑巡行：`bash scripts/test.sh tests/test_i1_motion.py tests/test_delayed_residual.py`。
