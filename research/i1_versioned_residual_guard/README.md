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

## VG01 結案 · 固定人工條件下通過，未授權真接入
預登 `263090d`（實作前已推並核實），鎖碼 `a361846`。[唯一原生 stdout](VG01_NATIVE.txt)，exit0。兩次定論來源 VR01/VC01 保持原封。C++ static_assert 實際通過（Model、Pair nothrow copy assignment 及回條 nothrow copy construction）。沒有改動正式 header，不重跑之前的兩個裸對照。

|實際拍／故障|共同採納後舊／新更新|共享上界|原發／輸出與對照|
|---|---:|---:|---|
|t0／t1|0/0|無|old 發1/8、new 發5/8|
|t2 同一切點故意非法 new origin|0/0|無|domain_error，last 仍為 t1；完整回條逐值相同、無本次結果發布|
|同 t2 更正一次|1/0|15|old Applied、計原發1/8；new 發5/8|
|t3 跨版重報X|1/0|15|new 原生 Missing／共同回條 shared_uncertain=1；無分|
|t4 新的採樣Y|1/1|35|new Applied，計原發5/8；新發405/808=0.50123762376237624|
|t5／t6|1/1|35|t5無到期；t6 真 Missing（非 shared Uncertain）無分|

兩個相依的試件執行（帶故障、同資料 clean）逐值比較7個共同採納切點的原生 output、score、兩計數、共享上界、overlap旗與最後回條完全相同。**不是兩套獨立世界或樣本**。帶故障序列的發出4個，真正已評 **2/4**（X和Y各一次），shared Uncertain 未評1/4，真 Missing 未評1/4；同樣本跨版本重報不產生第二獨立量測。1 次故意失敗及原同拍修正不計第5筆預測，不將拒絕前的 temporary old update 稱 live 學習。新發 t4 沒有後果標籤，不能以數值符合解析當成預測品質達標。原錯例中無法共同重試的問題在此固定本地副本中得到**條件回退證據**，不是跨程序、持久儲存、權限撤銷或未知提交恢復。隱藏 native bytes 未獨立逐位檢驗；雙方同cut重試及7拍後續同值支持本序列的可觀測回退。

**資源**：原生單Model 2,104 B，裸雙體4,208 B；固定共同 receipt 128 B，pair live state 4,360 B，live+stage同時8,720 B，這次帶 clean 對照的固定最大 pair payload 13,080 B；未含單原生實例內部的 local copy/矩陣/stack、輸出和其他程式狀態。不是 4 KiB 以內的單流替換。GNU time 整個編譯及運行 0.96s（user .85、sys .10）、max RSS127,212 KiB；單純試件 run 0.00s 對時鐘精度、RSS3,612 KiB。輸出1182 B、binary36,536 B、兩計時共106 B、stdout/stderr空，結束暫存目錄41,920 B（不是量測實際峰值）。採 `-pipe`、全新 TMPDIR、每檔上限1024 shell blocks、timeout90、單核11，未觀測臨時目錄的連續峰值；報固定同時 payload 與實測程序RSS，不將最終檔案尺寸誤作峰值。

```bash
out=$(mktemp -d); export out TMPDIR="$out"
(ulimit -f 1024; timeout 90 taskset -c 11 bash -c '
set -eu
g++ -pipe -std=c++17 -O2 -Wall -Wextra -Werror -Inative/world research/i1_versioned_residual_guard/vg01.cpp -o "$out/runner"
"$out/runner" > "$out/native.txt"
')
sha256sum "$out/native.txt"
du -sb "$out"
```

stdout SHA-256 `e8508c88c30e21f80749366fea99be66e5815aa6787562af435fb3614a18f66c`。重現請選允許且空閒的 CPU，不直接重跑舊主控矩陣。原 `native/world/delayed_residual.hpp` SHA-256 仍為 `097eb0362af24212a179b523d90bab61737128967f8f38746d559e6c9d40ceff`。

**保留條件／不升級**：唯有已授權且同一個體/物理流、可信的原採集時間界與取得時版別可用，且單執行緒允原子替換的緊域，才有本題候選的含義。precheck 在排重前保留原 malformed interval/target_tick 拒絕邏輯，這些新增負控本輪沒有再量測；不同合法物理採樣若採集區間確實重疊，會保守捨去，不能宣稱判出一定是重報。跨版 score-only 合法多預測評估和每次獨立更新分流未測，不能擅自更改原者。原採樣識別與共享時界無正式可信提供者、真父版本換代、持久/跨程序事務、並發、異常來源及記憶體長期預算皆未驗。這個小候選可供未來確定真正 caller 後**重新依規約評估**；不採納新正式 Runtime、writer 或權限，不以此補未開 J2、I1 或 First Mind 的證據。保留 VR01/VC01/VG01 三分支停止點；本方向收束，不為假想 client 繼續堆 router 或添加同構矩陣。

同一回合的科學及技術 Dot 於執行前核預登／凍碼，事後各自唯讀核原 1,182 B 收據摘要、逐拍分母、上界與手算405/808，皆同意只收上述條件工程。clean 是同一候選的無故障反事實，不是獨立方法或重新驗證 VR01 單版本零退步；固定摘要行由二位覆核者各自逐行重數，不能當額外獨立樣本。收件交主控，不自簽正式能力。
