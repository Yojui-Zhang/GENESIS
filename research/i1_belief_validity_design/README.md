# I1 · 信念的適用性、查證期限與重取用（方向覆審）

**PAPER-ONLY / NO READY / 0 CODE / 0 RUN / 0 NEW DATA。** 由 VAC01 aggregate-only 12cf54c97de8abd5209f8deb8b23e5fd8dc21579 建獨立分支，保留已獲各自限定授權的舊原件備份，不繼承它們。此案只記錄原生三 Dot、主控及 Gemini 的研究方向裁決，不修改 Runtime/GSC、正式 AL-1.4、主線、驗收或任何 HOLD，不再跑 VAC01。

## 真已觀測的問題

[VAC01 聚合結果](../i1_virtual_adaptive_control/RESULT_CLOSE.md) 顯示自己實際取得的合法歷史在相同當前資訊下可以影響實際動作（4/8 exact clear-cut，保留對清空平均收益 8.9509745%；僅兩個相同初始機制的配對根有整段收益，三負三平）。但 EW 與 FIFO16 在全部10根的公有 wire 和物理回條完全相同，強 continuous S 更佳，未採用新演算法。**S 真 law 不在其條件支持集有12次 fresh 決策，其中8次仍有條件 strict certificate，7個 exact interval miss 均在這些 stale 支持狀態，5次 miss 且有 certificate，最大距離0.00144803686rad。** 條件支持的數學正確不代表現在物理 law 仍屬該支持，更不是無條件授權。此為獨立实际稽核結果；下列均只是未執行的紙上方案，勿混同。

使用者的信念存續時間概念延續 [D/S/B](../i1_belief_consolidation/README.md) 和 [反轉覆審](../i1_belief_reversal_design/README.md)：形成時間、最後有效查證、合格支持根、來源依賴、行動承諾／成本不能混為一個硬化數。變化率及持續可觀測性若有校準模型，時間才可作條件資訊；無新收據不補投票，舊摘要無根可核時只能形成先驗／查證候選。人類研究方面 [Heald、Lengyel、Wolpert 2021（Nature/PMID 34819674）](https://pubmed.ncbi.nlm.nih.gov/34819674/) 的上下文推斷區分建立/更新記憶與改變既有記憶的表達；[Gershman 等 2017（eLife/PMID 28294944）](https://pubmed.ncbi.nlm.nih.gov/28294944/) 的理論把經驗分配至統計不同的潛在原因，推斷相同才修改原先記憶，否則建立新記憶。兩 DOI、期刊與摘要已核，僅作方法靈感，不推出日曆年齡本身增加證據、主觀意識或 GENESIS 優先模型。

## 拒絕重作的紙上反例

### A. 條件信念排名與全範圍行動約束分離

原 solver 的假想短程 I=1/8, dt=1/32, T=.5。低 k=5/4,d=1/8，付費 u=.125,0，紙上 t1 theta=5/4096,omega=5/128，t2 theta=5015/2097152,omega=2455/65536，當前量化 q=(10,153)。本人兩收據僅支持 634≤512k≤646、22≤5k+160d≤34；假想第三步仍低規律或未告知換 k=3,d=1/8。目標來自 quant drift+tau_goal/128，tau_goal=.125 或 .25；約束 |Δomega|≤3/32 等同本虛擬閉模型 |tau|≤3/8。全公開 k[1,3],d[0,1] 加 state±2q torque 誤差，僅 u=0,.125 准入。全域 minimax 對兩目標依序 u=0,.125；僅局部支持策略 .125,.25；全域准入、局部排名的 split .125,.125。四紙上 outcome 的 theta absolute loss 分子（共同分母 2^30）如下。

|paper strategy|low goal stable|low goal changed|high goal stable|high goal changed|total|
|---|---:|---:|---:|---:|---:|
|global|1163107|1198212|900963|898940|4161222|
|split|147613|1947516|900963|898940|3895032|
|local|147613|1947516|409757|2046976|4551862|

local changed/high 的裁切 torque .5 使 Δomega=1/8，超約束1/32。split 在聲明 envelope 內准入不失違，但 **兩目標 split 都選相同 max-admitted .125，固定簡單策略完全相同**。不能為獨立學習效益再造實驗；S 的讀值歷史不同也不構成策略增益。紙上計算無 actual world run。

心理反審的更強同當前狀態例：I=1/64,dt=1/32,T=.5，舊 k∈{1,3},d=.5−k/32，正負各兩個相對教學命令 (+1/8，回到該段起點；−1/8，回到該段起點) 可使兩個合法前史最終回到同 theta0、omega0，不重置。第五步隱藏 law 可保持或換；goal theta+1/64 (tau .25)，上界 thetahat+97/4096，menu e=0,1/16,1/8,1/4。全域 box 與量化 η=41q/64 讓 e1/8准入、e1/4拒絕。舊低/高的 belief-ranked guard 依序選 e1/8,e1/16；robust minimax 均 e1/8。下列 stable/changed 四列 torque-goal abs error，仍是紙上模型：

|施策|1→1|1→3|3→3|3→1|total|
|---|---:|---:|---:|---:|---:|
|belief-ranked guard|.125|.125|.0625|.1875|.5|
|robust minimax|.125|.125|.125|.125|.5|
|unguarded old belief|0|.25|.0625|.1875|.5|

unguarded old-low changed-high 有1違約；guard 有相反穩定收益／變化損失且全體與強基準打平。兩例不是安全系統評測：只在聲明一步閉模型的數學約束，實際綜合 control、sensor/model envelope 及遞迴可行性尚未立證。正式 AL-1.4 已區分 G5 提案和 G4/GSC 檢核，並非新架構。Gemini 獨立純摘要反審實際退出0，指出 split 是標準 robust filtering，應加同一准入集合下固定 nominal/random/最大簡單動作，且 local 排名可於 shift 後失效；遞迴可行及模型域限制不能忽略。根據固定 max 與同狀態強基準負例，**拒絕實驗，不改型或調門**。

### B. 有界移動 gate 的觀測有效期

不同機制但仍已被解析裁決：紙上合格 gate 速度每格/tick≤1，座標格 L=1/32，actor half1，gate center(x,4,0), half(2,1,1)，靜止 stop center(−3,4,0), half(1,2,1) 防 gate x<0；起點(0,0)，goal(0,8)。直接 UP8 若 x_old−age≥8 可證通過，跨 y3..5 末段需 x≥3；永遠可行的繞道 L6,U8,R6=20。WAIT+local peek 真付費一步，fresh x≥8 才直走，否則繞道；若舊 lower≥8直接，若 peek後 upper<8直接繞，其他情況先查，宣告 robust worst regret1而不查最差11。五紙上 roots x_old/age 依序12/3、8/3右移、8/3左移、3/0、8/0，解析費用 8/9/21/20/8=66；always-peek 9/9/21/21/9=69；never-peek robust 8/20/20/20/8=76，另共同先前等待9皆須列。不是實際測得費用或學習性能。

相同舊 x8/age1 到 x7、付費 peek 同 x7 後可能向左右移，兩完整合法史仍相同；robust 皆繞，強制直走在左移紙例 y5遇 x2 會碰。時間只借已聲明移速和行動時刻推導適用性，不是信念強度本身。該例若未來有真 evidence-validity API 的 caller 可作已知解析驗收對照；現下只是已可精確解的單一機制、無新 learned receiver 或新的決策未知。**拒絕再造虛擬測試**，不擴 gate source qualification。

## 實質下一題的必要條件：基於本人經驗的 archive retrieval

已存在 [BP01](../i1_bounded_provenance/README.md) 的來源逐出/重播負例、M06 的反轉失敗/撤回、[VRD02](../i1_virtual_route_recurrence/RESULT_CLOSE.md) 自己付費選 probe 的 recurrence conditional-rates 無採用、[VSI01](../i1_virtual_servo_inquiry/RESULT_CLOSE.md) 固定已知支持家族的等費 active inquiry 追平精確解、VAC 真控制 consumer。既有 identity_belief.evidence_history 是離線根去重的二元 odds；autonomy.decide 的 seek 不讀私有文字記憶。沒有現成合法 persistent archive receiver；不能把 new 欄位接進 Runtime 便聲稱有學習。

目標候選：連續不重置的虛擬世界，真 hidden A→B→{A/B/novel}、本人依自選付費行動的實收合法歷史自行形成/失效/儲存有限歷史支持，而非提供 A/B 機制參數表、phase標籤、復現時鐘、hidden data 或根答案。已失效 archive 只作選 probe/有界先驗，不能冒現存證據或反覆投舊根。需有可辨識且真正改變後續動作收益的 paid query; public query opportunity 不可洩漏真變點。新 goal 由外部在合法時點披露；一個保持、回歸舊 law、同 cue 假回歸、域外/novel 與未獲回饋負控都保留。必須對比相同 bytes/步數/資訊的 recency/reset、固定/隨機/跳過 probe、同資訊強 archive/mixture **包含 novel fallback**，真正 outcome 與 paid 成本只來自已選 action；證據與信念的適用域和正負結果分開。

但目前最便宜實際 motor 機制只有一個 torque 觀測：在未裁切、合法新前後 state 時 (k(u-hat\theta)-d\hat\omega=z\pm6q)。單一查證只限制連續平面的一條帶；novel pair 可落在與 archive 同一帶內而不同未選 u 的後果仍不一樣，尤其隱變後不能當真 A 復原。沒有獨立校準 recurrence/novel likelihood 或新觀測變數時，嚴格用完整新 support 的 robust 策略和合理強 mixture 已可說明候選的資訊界限。單純在 VAC 時間表多加切換、指定有限參數表或新 archive 命中分類只會重新驗條件支持與先驗；另掛 bank 不證決策優於同資訊 bank，更不證人格。若真有 distinct consumer 能在相同代價下從自有歷史降低查證、跨新機制改變後續實際任務成本、且未回歸時不受僵化歷史牽制，先凍結明確 falsifier、同史異果與強 mixture，再由獨立源/運算/科學覆審決定是否准入。現無足夠可辨的具體新收益設計，**NO READY，不開 branch/code/run 或調 VAC；繼續找真正新依賴**。本記錄不是正式研發規約或新的 HOLD。
