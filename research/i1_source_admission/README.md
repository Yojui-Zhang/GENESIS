# SRC-N01｜新真來源准入：有限官源文獻審查

**NO READY、僅來源決策、待主控審查。** 2026-12-24，`dot/i1-source-admission-01`，公開基準 `37b04104a304abda0ef4ebd98a24772c01695122`。依 `HANDOFF.md`、`PROJECT_PLAN.md`、`docs/SOURCES.md` 與前次 `287037b:docs/I1_EVIDENCE_ADMISSION.md` 的判準。本輪最多三個不同新候選，只查作者公開論文與資料索引；不重搜或重啟舊 EV、GP/P3、DGLTPS、RMPD、Wheelbot、Two-Tank、R6、FingerOne、A3、其他 HOLD。判準：同一完整運行中可知的事前多步計畫、可追溯的真作用履歷、獨立實測後果、採樣與可用時間上界、根/重置/失敗分母及明確授權，缺一項不進資料主評。無新結果即停，不建立 reader、下載資料、模型、預檢或試驗。

## 一個接近的不同機制：柔性連續體，非剛體名義 IK 或水箱

Georgilas、Bailey、Pekris、Atkins（2024），[University of Bath 研究資料 v1，DOI 10.15125/BATH-01392](https://researchdata.bath.ac.uk/1392/)，兩包均 CC BY 4.0；[Pekris 等，2024，Front. Robot. AI，DOI 10.3389/frobt.2024.1358857](https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2024.1358857/full)。具真正不同的柔性體變形與張力控制，值得保留**候選**而非擴大舊試件。

- 論文 §4–5 明示需求路徑經離線 MATLAB 逆模型計算，整段張力需求送往 Arduino，再由 100 Hz 的張力閉環執行；控制量、固定事前需求與低層馬達輸出不同。負載計測張力經 ADC 以控制迴圈頻率取得；獨立 OptiTrack 以六台攝影機、七個標記測柔性骨架形態，校準聲稱最大追蹤誤差 0.1 mm。這是實測張力與獨立位置後果的**實驗方法證據**，不是假設命令即實際張力，也不是已核資料原件。
- 官庫 **Data** 區：`Model_Data.zip` 37 MB，列 5 路徑之 MAT 需求資料；`Experimental_Data.zip` 122 MB，列 5 路徑之 CSV 追蹤與 XLSX 控制器資料；**Documentation** 區另述實際張力記錄。相對地，論文 **§6 Results 第一段與 Table 1** 報 6 種需求路徑（水平、垂直、斜線、圓、方形、S 形），每種 3 次。**這是新查得的來源分母衝突**：不能將 6×3=18 挪作已發行獨立根，也不能由 5×3=15 臆造原件完整性；無法知道少哪種路徑、因何缺少、是否只為說明差異。官庫公開頁沒有另一份 README 解釋。
- 未證 OptiTrack 逐筆採樣／收到資料之時刻、跨控制時鐘及誤差、每根需求版本與實際開始／停止及控制紀錄的對應；100 Hz 是張力控制迴圈，不是雙流可用時間界限。即使同一時標，某位置讀數在決策前收到與延遲到決策後才收到可留下同樣事後位置表。高精度定位也不能解此時序反例；不能將後處理對齊、未來實際張力或未來 OptiTrack 讀數回填到私史。攝影標記原本是外部量測，不自動是代理私有感官。
- **再查條件**：有官方發布的單一真 run 之事前需求指紋/開始、實際作用或張力時間流、獨立位置採樣/接收時界與跨鐘誤差，以及同根對應、重置與全嘗試（含中斷）索引；另提供官庫五路徑和論文六路徑的具體正誤/缺測說明。全數確認後也只提請主控獨立審查資料預登；不能自行開新 gate 或主評。此源當下最值得保留單一重查入口，無上述新增證據不重查。

## 另兩個官方候選；不追進資料

|來源（固定版本、CC BY 4.0）|有據與阻斷|
|---|---|
|Yilmaz 等，2026，[UR10e Bus Chassis v3，DOI 10.17632/xsnpgfz5mb.3](https://data.mendeley.com/datasets/xsnpgfz5mb/3)，官庫 Description/Methodology|110 個運行（11 個規劃器，各10次），事後整理的計畫 JSON、控制器日志、真關節/末端力矩和模擬視覺各有描述；50 Hz、NTP 對齊 ROS header 及 Kafka 緩衝限於作者管線主張，不證實際執行前的逐 run 計畫版本與跨流收到時界。相同起訖條件不證新指令族、完整失敗分母；只查 metadata，既未驗檔也未取得原件。此源不另做 RMPD 類似管線預檢；須有控制前帳本、接收時間證據和獨立族切分才再查。|
|Krauspenhaar 等，2026，[Differential-Drive EDMD v1.0，DOI 10.18419/DARUS-5799](https://darus.uni-stuttgart.de/dataset.xhtml?persistentId=doi:10.18419/DARUS-5799&version=1.0)，官庫 Description/Engineering Metadata|250/500 ms 離散姿態前後配對，外部光學追蹤，20 參考路徑/採樣時距。但任意輸入路徑有先擬合再合成 transition，與直接恆定命令的實測配對不同；不得當全部獨立真世界或串接成私史。實際輪軸/控制履行與可用時間、完整多步根尚不足；官庫 README 連結的公開文件頁 DOI 10.18419/DARUS-5799/1 可查 metadata，但內文直接取用未成功，本輪不改入口重試。只有原生全段的事前序列、實際輪速/控制履行、量測及可用時間清單才再開審查。|

**再現與停止。** 本輪固定三個官源，完整重查入口為上列直接資料網址與 Bath 最新公開 v1 配論文 §5–6/Table 1；不需重現舊研究，也不需解壓。分母：候選 3，准入 0；下載原件/解碼/真資料列/新實驗根/訓練/原生執行皆 0。未計測原始網頁流量及 CPU/RSS（不作性能比較），無第二主機或 GPU。文件是唯一新增本機產物；無資料、論文副本、憑證或原件納 Git。依此決策停止新來源檢索；不把近似候選包裝成實測/獨立盲評/First Mind 成功。AL-1.4、M1/M2、各 HOLD 不變。
