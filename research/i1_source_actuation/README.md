# SRC-A02 · 三個新物理控制來源的准入資格（僅元資料）

2026-12-24。獨立於版別研究，base main 37b04104a304abda0ef4ebd98a24772c01695122。依 [PROJECT_PLAN](../../PROJECT_PLAN.md)、[SOURCES](../../docs/SOURCES.md)、[WAKE_COST](../../docs/WAKE_COST.md) 的真命令/實際作用/獨立後果/批次及因果可用時間條件。C01/R01、I1 舊限制不重開；排除已查 RMPD、Mini Wheelbot、EV、GP、GP/P3、DGLTPS、Two-Tank、APMonitor、UCI447、FingerOne，以及 [SRC-N01](https://github.com/Yojui-Zhang/GENESIS/blob/c4f89ecad214e14a81ad45a0bf6d48b911c3be38/research/i1_source_admission/README.md) 的 Bath / UR10e v3 / DaRUS。只限三個新作者來源的官方索引、方法和小型刊登的原程式文字；**未下載任何真資料包、CSV/NPY/PT、影像或正式持出，零數值讀取、零實驗、零外部模型、零作者聯絡**。未讀取用者任何私有資料。待主控採納此份資格回條。

## 1. PACE · 最優先條件候選，仍非 READY

Bjelonic、Hutter，[ETH Zurich 官方資料 DOI 10.3929/ethz-c-000783505](https://doi.org/10.3929/ethz-c-000783505)，v1.0、CC BY 4.0、2025-09，單一 ZIP 2,206.97 MB，範圍包含實體驅動器、單關節/單腿和整機移動，另有處理後資料及可重現程式。論文 Bjelonic/Tischhauser/Hutter [arXiv:2509.06342v2（2026-07-31）§2.1、3.2.1、3.2.2、4.1](https://arxiv.org/html/2509.06342v2)、[正式 DOI](https://doi.org/10.1177/02783649261459628)。

**比先前來源強的必要條件**：作者是在固定基座下用明示掃頻位置參考而非事後從位置反推指令，PD追蹤，並聲明參考與量測有時間對齊。§3.2.1 分開單驅動器的電流指令掃頻與10 kHz實測電流（不是直接量得關節扭矩）；機械段以2.5 kHz紀錄、五實體載荷條件×三PD配置×兩補償韌體狀況，共30個實驗。§4.1.1 說明其中一個高增益重載有機械破損而被排除，不可把 30 或29 當已核完整正例或用忽略失敗提升分數。全機段另有 Minimal 的不同步階參考驗證、Tytan不同PD設定；這些是公開描述中的設計軸，不證實每根獨立性、完整路徑或交叉分配，亦非主控已凍切分。

**一次小型作者 reader 核對**（未執行、未讀資料）。[官方程式庫](https://github.com/leggedrobotics/pace-sim2real) Apache-2.0；查公開 HEAD 7ad0f45db5ed01103543ddc25a812fef61a998ab。Git樹29,350 B；下一次同公用 API 查詢回 HTTP403 rate limit，保留此結果，未登入、不繞過或重新嘗試該 API。已定位的3個小文字檔各≤13,789 B：

|官方文件／pin|SHA-256|與本題關係|
|---|---|---|
|[fit.py](https://github.com/leggedrobotics/pace-sim2real/blob/7ad0f45db5ed01103543ddc25a812fef61a998ab/scripts/pace/fit.py)|6d2a68939867ddde9761edf0421c1aadfc9aa2155a8a7fc134a02e974d49d87a|torch.load 載入 time、des_dof_pos、dof_pos；使用 time 長度、index 與 simulation dt 比較，無每筆命令發出/成功施加/encoder acquisition/availability 雙時界契約|
|[data_collection.py](https://github.com/leggedrobotics/pace-sim2real/blob/7ad0f45db5ed01103543ddc25a812fef61a998ab/scripts/pace/data_collection.py)|13cd007447c088e312f25051f130fb1f387d2506d968281625640322d15acf12|官方此檔是**模擬**資料生產，用預造 time array、步進前位置與步進後target存三欄，不代表 ETH 真 raw NPY 的資料紀錄語意|
|[cma_es.py](https://github.com/leggedrobotics/pace-sim2real/blob/7ad0f45db5ed01103543ddc25a812fef61a998ab/source/pace_sim2real/pace_sim2real/optim/cma_es.py)|33e1e009b5a6a5d7b41a6bd4ea4bb84fa439d5a8b8a73a25efb736062be0d5a7|優化器保存模型/軌跡/evolution，不提供原始真 DAQ trace 或批次來源表|

官方資料庫表示 raw/processed NumPy；Git fit.py 接 .pt，不應視為兩者已核相等。此 reader 的 time 欄或 paper 的同步主張不能直接證每實體通道何時可供當事人使用、更不能將 model-fit delay 當真命令到達時間。[官方教學的 delay mode 註](https://pace.filipbjelonic.com/tutorials/basics/) 也明示論文使用的舊模擬延遲語意和當前預設不同；這是版本差異的反例，不引入任何程式。

**維持候補/NO READY。** 只在主控另准元資料 gate 後，優先要求官方 archive member names/size/hash 及單drive raw manifest（不是明文值或 holdout）、實體錄製程式及 run/command/receive/acquisition/available clocks 對應、自變因來源與完整失敗收據；若 official preview/擁有者已提供合格小 schema，不必為2.2GB先取整包。缺一項則留未知，不開、無自動重試。若日後全部成立，限定問題為單致動器的**事前參考對實測響應的逐時預測與既有個體在線適應**，以整次實驗及留一載荷/控制設定、明示同條件固定解析父與強基準、故障分母分割，不能按 row 切或由文獻的30組設想出已可用 split。能判別獨立實體電流/實際關節狀態但無量得扭矩或未證實施力劑量時，只作控制器參考→實測響應的持續預測，不能稱已量得所有力學因果或自主作用。完整准入/正式預登與主評需主控和獨立覆核。

## 2. NAD Neural Actuation Dataset · 排除本輪因果主評

[作者数据卡](https://huggingface.co/datasets/frankzydou/NAD)、[資料 schema](https://github.com/Frank-ZY-Dou/Dynamics-Modeling/blob/1c308f8012c7ef954528b1754150bcca5b09d8c7/NeuralActuator/docs/dataset.md)、[原作者 teleoperation 說明](https://github.com/Frank-ZY-Dou/Dynamics-Modeling/tree/1c308f8012c7ef954528b1754150bcca5b09d8c7/NeuralActuator/teleop)、[採集程式](https://github.com/Frank-ZY-Dou/Dynamics-Modeling/blob/1c308f8012c7ef954528b1754150bcca5b09d8c7/NeuralActuator/teleop/omx/dxl_arm.py)。作者明示 MIT 資料許可（不含第三方 robot assets）；公開代碼 current main pin 1c308f8012c7ef954528b1754150bcca5b09d8c7，未驗其恰為每份釋出資料的實際錄製版本。

正面：OpenManipulator-X 以 leader 指令與 follower 位置、電流、PWM/速度等約58.8 Hz紀錄，部分 force_sensor 抓獨立6軸 F/T；350 OMX、100 SO-101、35 Franka任務分配/軌跡（對應的實際獨立根與共享反事實未知），文件分配約8/1/1重複命令試次。保留這是可見實體量尺，不否定其原研究目的。

實質限制（已查生產端而不是單看欄名）：dxl_arm.py 的 record_data 在馬達更新失敗後僅警告而繼續，CSV 時間取自更新後之軟體時鐘；下一段另採最新 goal 及力資料，無各 channel 同一合法發出/實際馬達接收/量測取得與可用時界。力感測在獨立執行緒讀串列最近資料，更新共享的 xyz 欄而無採集 ID / 時間；紀錄端再讀這份最新值。故可合法生成「較新 CSV 時間+同一較早 F/T 讀值」的同史，無公開證據保證每一列是新採樣或該命令在量測之前已送達。保留缺測 sentinel 為未知；作者原訓練讀取器把 −999 映零並不適合本題。Franka 雖紀錄真 joint torque 與 commanded torque，不把已知載荷推算之末端力冒充真 F/T；原發布 pipeline 以未來 pos[t+5]*1.03 代理當前目標，直接移用會引入未來資訊。官方 validation/test 多為**同 commanded trajectory 重複**而非獨立命令族，作者明示影片與 CSV 並非逐幀同步。不取資料、不同名稱重新跑或補造採樣身份。若作者另公開可追溯硬體採樣時間、已接受命令回執和完整分組，可另由主控裁決；現不符合真因果/持續個體資格。

## 3. Copper Rings Insertion Attempts · 排除本輪持續學習主評

Simonič/Majcen Horvat，[DOI 10.5281/zenodo.6364950 v0.1](https://doi.org/10.5281/zenodo.6364950)，CC BY 4.0，12.1 MB ZIP（索引 MD5 61029a290d4512382cd6a11e53def18a）。300條具不同插槽與位置偏差的插入嘗試，含實體參考與量得 Cartesian 位置姿態、腕部 ATI Nano25 F/T、結果 RGB 圖；每個 entry 有日期時間標示。相關作者 [Sensors 2022, 22, 7962](https://doi.org/10.3390/s22207962) 有故意位移失敗與終點影像、時間序列力/力矩例子；不能假定各版庫存與文章所有欄位一樣。這比單純模擬有獨立實體結果，但個 attempt 的日期時間不是逐通道 acquisition / availability；公開 metadata 未證逐步控制命令如何事前達成、是否真回饋執行及正負例完整庫存。獨立反覆插入也不能拼成同一持久個體的連續命令與經驗。可作條件性的接觸／失敗分類來源線索，不作 I1 多步保序主評，不下載ZIP或試同家族其他庫。

## 裁決與退出
三者均非 READY，PACE 是最強的新條件線索；具預排 reference、實測響應、可解釋一個已公開失敗及事前可分任務軸，但關鍵 acquisition schema、可用時界、授權的實際輸入對應及完整失敗/切分仍未確認。NAD 是直接讀作者原 recorder 所證的異步樣本與未來代理反例；Copper Rings 未證逐事件時序。資料 payload 0 檔、0 byte、0 holdout、0 模型/世界/真實控制試驗。查閱官方 code 共26,091 B（上述 PACE 三檔），僅文字分析，未保存第三方原件或執行；其他公共網頁 metadata 不列入機器量測或資料下載。外部 API 403 不是實體資料缺陷取樣。**停止擴搜**；本輪沒有可自行放行的合格資料，不重開原有 HOLD、C01/R01 或 WAKE_COST。後續應在主控許可的已有實際 caller 與必要接口上作工作；沒有新真來源或真正機制需求時，不把更多合成件稱認知突破。
