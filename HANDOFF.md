# GENESIS 新對話交接 · R4c → 感測證據充分性

先讀 [工作規範](AGENTS.md)、[AL-1.3 §5–6](docs/ARCHITECTURE_LOCK.md)、[需求](docs/REQUIREMENTS.md)、[計畫首表](PROJECT_PLAN.md)、[R0–R1 實驗](docs/REUSE.md) 與 [驗證規範](CONTRIBUTING.md)。本文件為進度索引，架構以 AL-1.3 方案 G 為準。

## 目前位置

發起人核准的 AL-1.3 §5.6 與統一排程見 682c30a。接續先核對 git status -sb、git log -4 --oneline、git diff --stat 及 git ls-remote origin refs/heads/main。保護本機 workspace/reuse 下的來源及不可覆寫結果。

- [R1b](docs/R1B.md) 依 16355b1 封存，三種子、四臂各 80 更新。資料、還原與八個原生探針通過。最高平均損失改善 0.001398%，未達 1%，不開長訓或留出。原部署不變。保留 56 件挑戰與另 12 件封存，類名曾曝光，不可宣稱整族終局盲測。該輪 TRELLIS.2 只移植調制區塊。
- [G5 C1/C2](docs/COGNITION.md) 隔離研究已完成。讀取經驗與判斷是否有足夠證據需分開。干擾放大後可用性失敗，C++ 與原參考最大差超限。保留原規則、獨立情緒與先前失敗，未接入世界。93101 未用。C2 停損，不改閾值。
- [R1c–d](docs/R1CD.md) 完成，條件有影響但區域分支弱。替換主幹短跑退步 17.01%，不續訓。原生兩題相符。
- [R2a](docs/R2.md) 27 次原生請求揭示 9/9 貼圖位置歧義，離線錯綁拒絕 18/18。R2b 原生靜止面心 11 件 × 3 預算逐位元一致，求值少 75%，未證端到端加速。R2c 六件八個作者節點回放通過，ToyCar 擴充未知。R2d 八通道五件通過，WaterBottle 80 面混合手性，三組皆拒絕整件，維持 HOLD。R2e 逐面未知通過，保留 4430 個有效面，另 80 面仍未知。R2f 六節點串流通過，少讀 32 MiB，7 面方向及鏡片透射未知。
- [R3a–b](docs/R3.md) 原生投影 32→2，36 次逐步及產物一致，未證加速。共享主幹 S2、S3 幾何誤差增加 12.12%、19.43%，不升級。原錯配只改 18 件，另做 241 件全錯配並重現原七臂。
- [R4a](docs/PHASE4.md) 等讀數比較完成。保留 40/50/58 合成基準，T54 反向與 T50 撤力同解，提前與延後皆未達替換門檻。禁止將研究候選寫入世界或個體，不自動啟動舊 B 系列。
- [R4b](docs/R4B.md) 庫內條件集合通過，庫外 T59 減半 384/384 漏拒。禁止將庫內單例視為確因。
- [R4c](docs/R4C.md) 有界高度決策合成研究通過。相同讀數下超界脈衝仍有 768 次錯答。下接獨立感測與固定任務閾值，先登記新切分，未知作用上限不得直接套用。工作站 bin/cuda 可用，pkg-config 未找到 Qt5Core、sqlite3、jsoncpp。跨機測試尚未授權傳輸。
- 本機 GTX 1080 Ti，R4a 採 CPU FP64。沙箱內 Starlette TestClient 卡在 asyncio，另用主機 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 bash scripts/test_cuda.sh 完整回歸 434 passed、9 warnings。CUDA 測試通過不等於本輪模型已做 GPU 品質驗收。
- 已授權工作站的 RTX PRO 6000 通過 CUDA 核心、PyTorch FP32、BF16 與權重還原小測。2080 Ti 啟動報供電不足、Xid 140，雙卡未通過。工作站研究只用驗明的 PRO GPU，透過指定專案根目錄下 bin/cuda 執行。遠端檔案、環境、暫存與結果均留指定目錄，不修改 base，不公開登入資訊。單卡煙霧測試不替代專案驗收。
