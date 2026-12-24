# VG01 · 兩個已知版別的共同切點：條件原子性與一次採樣

**預登記，待審條件式工程。** 從 [VR01](../i1_versioned_residual/README.md) 公開結果 `6ae027896e529a1bb8cdb598b9418b19eabbfdba` 派生（含待審 [SM01](../i1_self_model/README.md) `f152c156…`）。另唯讀參照兄弟研究 [VC01 原始回條](https://github.com/Yojui-Zhang/GENESIS/blob/a70149d4736498a8c1974d0124d9aa13e768c69e/research/i1_version_cut_atomicity/README.md)，不合併其歷史。main `37b04104a304abda0ef4ebd98a24772c01695122` 的原封 header SHA-256 `097eb0362af24212a179b523d90bab61737128967f8f38746d559e6c9d40ceff` 完全不改。

VR01 原生負例顯示每版本獨立時間上界可重複採同樣本；VC01 單實例各自原子不代表共同原子。此題決定：若**未來真正 caller 能合法獲得固定父版本／唯一物理流採樣時間界及成功發出記錄**，兩個原樣控制器是否可在單執行緒研究試件內避免這兩個已確定的錯誤，而不放棄合法的新舊分帳或學習？這不是現有部署 bug。無已驗證的真 P1 父版本更換、跨版取得權或同時授權新舊回報。本題不生成真來源標記、正式 runtime、世界、授權、router、第二權威、持久交易，不開 J2/P0 或正式訓練/持出。

## 候選與資訊邊界（僅這個固定試件）
- 對唯一固定 H=2、人造可信單一物理感測流，配兩個原樣 `DelayedResidual`、共享 last accepted physical acquisition latest 及最後一次已發布的共同切點回條。沒有多流、任意版本表或動態 plugin。時間和路由（哪個合法已發 origin 到期）由此試件在觀測前固定；正式 caller 必須由有權、可信且可核實的 acquisition identity/時間界及原發 scope 提供，不可由共同 t、版本 ID、研究稽核、舊票、讀數數值或模型輸出偽造。相同 bounds 不等於普遍真資料可認證。
- 原語意對齊：僅在合法回報被任一實例 Applied 後，候選共享 latest 才前推；若又報出 earliest<=該界，即便不同版本/target_tick，擋在進學習之前，分帳為 **shared Uncertain**，讓該版本原實例以空讀正常度過到期（內部 Missing），保留另一版本結果；不冒充一筆真新讀，也不延長原窗口。先檢查 target_tick 及區間結構，不能通過丟棄輸入來遮掉異常；真缺測與 shared Uncertain 分列。此題有界且保守，不判重疊真新採樣是否應保留，不放寬原單流排除規則。
- 共同切點在**單執行緒本地記憶體**以整組候選狀態（two models+latest+最後回條）副本處理；old/new 都成功才換入；任一 throw 則不換入且不回傳新共同結果。換入必為不拋例外的 trivial/fixed data copy（確認 `std::is_nothrow_copy_assignable`）；不保證跨執行緒讀、真資料權利競爭、進程或電源中斷。原實例本身仍驗其合法 clock/window。無新感測、假 read 或繞開權限。

## 唯一預定序列的三個決策點
clock cut=10t，全局 tick0..6，每個 model 每拍都 advance；合法 origin 首特徵1其餘0、offset0。t0 old 發 anchor=1/8,target=[11,30]；t1 new 發 anchor=5/8,target=[11,30]（兩版已知，非正式資產版本，刻意 overlap）。t0/1 原發分只預測，不先學。之後：
1. **故障與原子回退**（借 VC01 失敗模式，不重跑其裸 pair）：在切點t2，old 合法收到 X（物理採集[15,15]、available16、值3/8、target_tick2），應在候選 old 內學1次、原分1/8 並暫更新上界15；同拍 new 收非法 origin anchor=−1,target=[31,40]，應 domain_error。拒絕後實際 live old/new learned=0/0、共享上界仍無、先前已發布的 t1 完整回條（new 原發5/8、old無新分）逐值不變；不得發布任何本次候選 old 分。從同合法 t2/cut 重試一次，new 更正為5/8，應共同提交 old Applied/原分1/8、new NoOrigin/發5/8、learned=1/0、shared_latest15。和完全未注入故障的同前綴副本走相同合法後續，兩者所有共同回傳/計數/上界相同；這是可觀測回滾見證，不宣稱原生隱藏 bytes 或全部系統交易等價。故障/重試屬同一序列非額外資料，不把 rejected candidate 算真學習。
2. **跨版重報**（借 VR01 overlap 反例）：t3 new 到期 t1，重報**同一 X**（同採樣/可用時界和值，只 target_tick3），即使合法窗仍涵蓋，必由共享界拒更新，new 內 Missing、共同回條 shared Uncertain、無原分、old idle，learned仍1/0、上界15。清楚列報：2個到期預測只使用X一次，第二題為未知未評，不製造第二個獨立結果。
3. **新合法採樣恢復**：t4 new 到期 t2，另一合法採樣 Y（[35,35]、available36、值1/2、target_tick4、新 origin anchor5/8,target=[51,60]）。必 Applied 原分5/8，new first residual=−1/8，原生下一次合法新發=5/8−(1/8)/1.01=405/808≈.501237623762，learned1/1、共享上界35。t5無到期且不發；t6 t4 未收到，是真 Missing、無原分、上界不變。其餘未發／warmup NoOrigin 不灌成功。所有 actual committed cut7拍、實際發出4次（t0/1/2/4）、不同真有效人工採樣2、有效原評分2/4、shared Uncertain1/4、真正 missing1/4。故意失敗1次、共同切點更正重試1次，命令嘗試次數與原發分母分開；另做一條同輸入無故障 clean control **非新增物理樣本**，比較每一拍已提交回傳。
- 按已固定等式手算逐欄核，所有計數/回條 exact、數值差≤1e−10；關鍵負控拒後不能保留任何候選結果；新合法讀必實際更新且 t4 發出值符合有理數。任一不符立即保留、停止，不改原 header。這是只反證兩已知失敗的局部機制，不提名為協調架構正式採用或 First Mind 證據。
- 單 CPU 90s，編譯+運行，暫存8MiB；`-pipe`、全新 TMPDIR、檔案大小上限，報結束暫存/保守上界及 measured max RSS，報單-model/pair live/candidate 同時複本與測試用 clean control 的大小，不把固定 payload 當成整程序峰值。一次正式運行；任何工程失敗亦原樣封存，無更多矩陣。此前 VR01、VC01 已記錄負例，不重新跑其程式；只承接其少量條件於新候選。
