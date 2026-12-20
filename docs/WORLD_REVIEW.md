# 世界因果與造物驗證 · 執行前協議

基準 a7c619c，原 E5 入口保留。新世界獨立目錄，舊資料只讀，禁止寫回。每階段先驗證再升級，拒絕、失敗、未知分列。三組不同受控對照無收益停止。無大型訓練及外部下載。

* WF0 CPU 30 分鐘、1 GiB。凍結 E0、production、B41、E5 與各臂摘要，1191 原生與 120 離線零不符。重現相機分支、神經串擾、假碰撞、孔洞代理、生命週期五組反例。
* WF1 CPU 60 分鐘、額外 RAM 4 GiB、磁碟 2 GiB。60 Hz，新原生單寫入、只讀歷史。600/3600/36000 ticks，0/15/30/60/120 Hz 及不規則、0/2/8 觀測，所有共同 tick 摘要一致。暫停 1000 次相機操作零寫入。100 組同游標競爭僅一成功，重送回原收據，衝突拒絕，故障不污染歷史。歷史攝影不分支，重力修改顯式分支。
* E6 CPU 30 分鐘、磁碟 2 GiB。固定 17/29/43 × flat/tall × 半軸 (1.85,1.35)、(2.45,1.75)、(2.65,2.15) × 中心 (.3,-.4)、(-.55,.25)。凍結模型比較固定孔、條件孔、adaptive、解析橢圓同抽面，另列雙孔和多件不支援。比較全分母拓撲、通孔、64 方向半徑 MAE、時間與峰值，原合法零流失，安全未知不放行，解析逐種子精度與成本雙優才升級。沿用 WF0 的 E4 及鎖區負例。只確認同族尺寸，未開封其他 test。
* WF2 CPU 90 分鐘、額外 RAM 4 GiB、磁碟 3 GiB。60/120/240 Hz，分離球零假碰撞與動能、1 秒自由落體位置速度誤差 ≤1%、無外力動量殘差 ≤0.1%、無額外能量。解析測件體積慣量 ≤0.1%。E4b 54 件保孔，E4a 干涉不放行。必須指定公尺尺度、密度，限定共軸移動且獨立掃掠，非適用工況拒絕或未知。驗證 MuJoCo 版本與授權。
* 交付雙觀測、暫停、回放、分支與銷套功能操作，失敗退回 E5。後續候選為材料形變、受限感知自主、跨域預測，均未授權執行。

## WF2 人工評閱紀錄

[操作及實拍](STUDIO.md)。實驗當時沿用 AL-1.1。補驗後採 [AL-1.2](ARCHITECTURE_LOCK.md)，未升級正式 Gate。回退用 `bash scripts/studio.sh --review`，不需轉換舊資料。開發起點 a7c619c。

### WF0 與 WF1

* E0 摘要核對通過。WF0 重播 1191 筆，982 通過、209 預期拒絕，零不符。另核對 120 離線摘要。workspace/wf/wf0/scores.json SHA-256 `e6d46f7ea37adc02c9552487916698e708b3d130a315940b404ccb1e4cf95d26`。
* 五組舊路徑反例可重現。T5 攝影機編輯分支丟失後續重力事件，攝影機提示改變 production 時序輸出，對角分離球多出 1 J，包圍盒阻斷 54 個合法孔，Cinema 對移除或改色有身份限制。舊路徑未改寫。
* C++ History 以 SQLite 交易寫入狀態及收據，校驗資產綁定及預期版本。100 組競爭各一成功，重送、衝突、注入失敗回滾、重開與歷史分支測試通過。1000 次歷史查詢未改版本及摘要。600/3600/36000 tick 定重力解析段按協議頻率抽讀，逐樣本與參考一致。一般取兩次、整秒八次，120 Hz 每 tick 重複兩輪。這是串行抽讀，零觀測只推進。未驗證八台並行顯示、1000 次實體攝影機操作或 36000 次逐筆落盤。
* Studio 實際由獨立執行緒逐 tick 提交至 T180。Xvfb 軟體 GL 實拍 workspace/studio/wf2-8uRuEthW/history.db.png。複製資料庫重開延續 T60 分支，T90 兩位置符合操作頁，原檔摘要不變。未涵蓋一般拓撲變化、生命週期、跨硬體重播或舊世界遷移。

### E6

每臂 36/36 通過該組封閉體、Euler 數、軸線及截面檢查。下列依種子 17/29/43 列平均半徑誤差（網格間距）和平均毫秒，峰值取全臂最大 KiB。

|孔型與抽面|MAE|ms|KiB|
|---|---|---|---:|
|固定粗|.503925 / .500315 / .530565|41.72 / 44.43 / 42.49|31736|
|條件粗|.052124 / .051443 / .052400|42.23 / 39.08 / 39.99|31552|
|條件自適應|.006567 / .007234 / .008647|120.28 / 121.70 / 122.56|38712|
|解析粗|.055140 / .055127 / .055127|36.45 / 38.09 / 36.58|31056|
|解析自適應|.008871 / .008871 / .008871|115.00 / 114.00 / 119.49|38520|

解析橢圓場採正規化半徑差，沒有精確歐氏距離保證。同抽面下逐種子更快但誤差更大，依預定規則保留條件模型。未證明跨族泛化或雙孔、多件能力。workspace/wf/e6/scores.json SHA-256 `5ace72ffe19dd0ed8aca9dc61462a99be48d2f1a1c6fb761fb8d547b9f321a0c`。

### WF2

* 獨立 MuJoCo 3.17.0（本機 Apache-2.0）RK4 三頻率測試。無地面自由落體 1 秒 z = −4.905 m、速度 −9.81 m/s。分離球零接觸零動能，等質量球正碰動量殘差 ≤ 3.747e−16，峰值動能 1 J。未包入 GUI。
* GUI 使用解析定重力。固定套筒 1 m/unit、假設密度 1000 kg/m³。帶符號四面體積分與 trimesh 對照 54 件，質量與慣量最大相對差約 4.59e−6、2.59e−6。解析立方體與非法尺度測試通過。投影三角形檢查半徑 0.7 網格間距加 0.06 間隙的共軸掃掠，E4b 54/54 通過。E4a 負例沿用 WF0，未另證明任意傾斜、接觸反力、可變形或材料破壞。
* 一般回歸 287 通過，一項 Starlette 警告。新增原生測試另跑。未量測全程資源峰值，未證明正式即時效能。

### 本機重驗

保留既有輸出，重跑使用新目錄。需本機研究依賴與既有模型。

```bash
sha256sum --quiet -c configs/studio_e0.sha256
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 VTK_SMP_MAX_THREADS=2
.venv/bin/python scripts/world_baseline.py
timeout 1800 .venv/bin/python scripts/verify_review.py workspace/wf/wf0-repeat
cmake -S native -B build/wf -DGENESIS_RUNTIME=ON -DORT_ROOT="$PWD/workspace/onnxruntime-linux-x64-1.20.1" -DCMAKE_BUILD_TYPE=Release
cmake --build build/wf --target genesis-sections -j3
timeout 1800 .venv/bin/python scripts/world_e6.py workspace/wf/e6-repeat
bash scripts/test_world.sh
bash scripts/test_world_physics.sh > workspace/wf/physics-repeat.log
.venv/bin/python scripts/check_world_mass.py workspace/wf/physics-repeat.log
bash scripts/studio.sh --world 17-flat-0 --capture
# 使用上一行列出的新資料夾代換 XXXXXXXX
bash scripts/test_world.sh workspace/studio/wf2-XXXXXXXX/history.db
GENESIS_TEST_CROSSINGS=build/ed/runtime/genesis-crossings timeout 300 bash scripts/test.sh
```

## AL-1.2 裁決前補驗 · 2026-12-20

預先固定 4ecfa72、同一資產與命令序列。CPU 10 分鐘、額外磁碟 256 MiB、無重訓。以無觀測逐筆提交 600 tick 為基準，另用 2、8 個原生讀取執行緒與單寫入者共用 History，逐版本比對狀態及鏈摘要，漏讀、變更、額外版本均須為零。Studio 暫停後呼叫 1000 次實際視角設定，同時檢查頭版本與摘要，保留原分支重播。任何差異先查交易與觀測隔離，不升級。此處不驗證多 GPU、八視窗吞吐或長時落盤。

結果通過。以 `bash scripts/test_world.sh workspace/studio/wf2-8uRuEthW/history.db` 驗證 600 筆無觀測基準與 6000 次讀取比較，舊實拍歷史副本續跑通過。共用記憶體 SQLite 連線和互斥鎖，讀取可落後寫入，未證明無鎖平行、磁碟吞吐或每次排程都交錯。沙箱無法連接顯示器，改用授權 Xvfb 軟體 GL 執行上述 `--capture`，新目錄 workspace/studio/wf2-NGdLFNKC。兩視窗交替 1000 次 View::camera，定期重繪，頭版本與摘要不變，T60 分支和 T90 回看通過。這是介面呼叫測試，未量測 1000 個呈現幀。
