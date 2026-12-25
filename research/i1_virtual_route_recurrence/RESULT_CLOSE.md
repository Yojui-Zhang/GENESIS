# VRD02 · 單次自選回饋收件及主控裁決（聚合收件及其後明確授權原件備份）

**ACCEPT — 閉合虛擬家族內的私有經驗取數與條件率更新工程；NO ADOPTION — 政策收益未過預登；NO RETRY。** exact prereg `a2f11c28695754e67c47409d3172c394929b5365`，exact run freeze `4f7cab79021bcc98131e43c62ea08a38922914de`，freeze manifest `c48814111998fdbf65e9032ec8d5a8d0ae8580d2da953e037ee1fb75d960d111`。同一個唯一 solver run 的原件由數學 Dot、科學 Dot 及主控三方獨立唯讀重建一致（沒有重跑）。Gemini 的事前反審 exit0 同意做窄條件 partial-feedback 比較，提醒已知生成器、有限樣本與同率負例；不冒稱 Gemini 另作事後原件驗證。正式 I1/M1/M2、AL-1.4、First Mind、First Genesis、部署、Runtime、P1 A–C、實庫及 J2 等既有門檻不變；本研究不改 main、任何正式架構或 HOLD。

## 實際三方收件及個體私有經驗

- 8 efficacy roots ×4臂，以及2個 C-only conditioned controls（不算 efficacy），34臂、136初始教學episodes、390返回episodes，共526 true simulation mounts。八根是唯一 efficacy 根數；種子確定性虛擬 panel，不把 arm、episode 或步階當獨立根，也不算 p-value。
- 原兩 trace 共34,874 records，其中16,182實付 command/solver/returned/valid/delivered pairs（五 tier 各16,182）、390 d exact precommits、34 begin、2,086 e；分 shard 8,144/8,038 pairs。全部 IEEE pre/post/vel、獨立近牆幾何、整數區域與實際 route/terminal 核對無誤，16,182 ticks 對應實距15,056L＋阻擋付費1,126；所有390返回達標。Q 的收據 OPEN111/BLOCKED155，D unknown124，錯誤0，D觀察到成功繞路仍然沒有未選路的標籤；教學真 A/B 未混入 p_X/p_Y。這是約束家族的真模擬回饋，不是實物數據或真人心理。
- 獨立數學審查讀原件重算所有16,182 pairs、390 d exact Fraction與每次 actor prior-count/horizon/Q/D argmin、actual seed schedule、所有 root-level cost gates，一致。科學審查重建實際合法 cue/history/cut/censoring/同史 pair、行動差異與費用/負例，沒有 hidden future evidence。主控獨立重算原件與 resource/seed metadata、與兩審查一致。三方均同意完整工程回饋，而非自評 PASS 替代獨立收件。
- C 真正 history-dependent witness：相同左側、相同 Y、episode index9、剩餘n=2，root0已實收 posterior counts(1,5) 選 D，root2已實收(4,2) 選 Q；不是預設 fixture ID 或只因 horizon。D 的12個返回 episode indexes 均有 A/B opposite-truth support，整個合法返回 wire 仍相同。兩 C-only controls 真選 Q/Q/Q；完整界前 prefix 3,340B，首次不同可見 RECEIPT 在tick159 (y7/y6)，宏截止後才能分 OPEN/BLOCKED。兩 controls 成本174/184 ticks（含各80教學），從 efficacy 全部排除。

## 八根 efficacy 實際成本（含各臂80×8教學）

|臂|合計 ticks|實距 L|阻擋費用ticks|返回 ticks|返回實距 L|返回 OPEN / BLOCKED / UNKNOWN|
|---|---:|---:|---:|---:|---:|---:|
|C 條件率分開 DP|3900|3616|284|3260|3168|36 / 46 /14|
|P pooled DP|3900|3616|284|3260|3168|36 /46 /14|
|Q 固定probe|3928|3616|312|3288|3168|36 /60 /0|
|D 固定繞行|4096|3904|192|3456|3456|0 /0 /96|

（L=1/32m、tick=1/32s 為模擬尺度，並非電力或焦耳；所有實付、教學和阻擋保留。）異質四根費用 C/P/Q/D =1942/1954/1954/2048；同率四根=1958/1946/1974/2048。整體成對差 comparator−C(P/Q/D)=[0,28,196]，異質[12,12,106]，鏡像兩組 vs P=[8,4]。C 在同率根4,5,6,7相對 P 的實際額外 ticks=[0,0,6,6]，合計12；最差負例同率兩根均多付6，不能靠異質收益抵換。

| 預登 gate | 裁決 |
|---|---|
| 合法來源、原件、正確 physical/DP、對照及資源 | 窄工程具備 |
| 8根整體嚴格勝 P/Q/D三者 | **FAIL**，P完全平手 |
| 4異質根三者嚴格勝 | PASS |
| 兩異質鏡像組 vs P嚴格勝 | PASS |
| 同率每根 C−P≤2 且合計≤4 | **FAIL**，兩根6/6，合12 |
| 真 history-dependent Q/D witness | PASS |
| D前綴同史異果／條件 control 首差 | PASS |

原凍結判定 NO_ADOPTION，三方各自重算一致。不得事後換 seed、放寬 harmful-loss / 整體嚴勝、只報異質赢家、調 Beta prior 或再加策略。候選 exact Beta DP 本身是簡單強基線，並非新演算法；真生成器是固定兩點 p 水準，當前模型不是該生成器的最佳 prior，而且在同率場景多計兩 context 真付費有成本。在特別異質線索下分開更新可以省費，卻在本實驗的完整預登面板中沒有 robust 優於 pooled 的新決策收益。

## 資源和原件保存

唯一一次外層退出0；33.62秒、峰值49,852KiB RSS；controller 33.566639661905356秒，child user33.233204/system0.207857秒，單CPU0、child reaped、stdout/stderr實際0 bytes，無timeout/pipe overflow。scratch 7輸出及目錄合計 actual apparent1,730,244B/allocated1,740,800B，另唯一 readonly seed input及0700 custody dir apparent4,161B/allocated8,192B；全部確切 file identity/mode/name/nlink/normal-file-cap、resource final self-audit及 seed 同原 hash/identity 驗證通過。實際 Landlock ABI1/no native truncate right 保留原限制，非一般 host quota 或 A–C 等價；只支持本可信 cooperation writer bounded run。

全部七原輸出（含兩空檔）及65B evaluator-only seed 原件保留本機未改、未清除；RECEIPT_METADATA.json 記原始 SHA256、apparent/allocated、mode/nlink 及外部執行結果。聚合文件與雜湊先行推送；擁有者其後明確授權**僅本專屬 GitHub 分支備份此批七完整合成原輸出及 evaluator seed**，知悉可還原隱藏 schedule。receipts/ 的七原輸出與 evaluator_seed.hex 為按原 SHA256 核實的 byte-identical 備份；原件仍保留。本授權不涵蓋其他研究資料、私人檔案或 main 分支。後續如合法衍生 actor-only 視圖，只能以真 c/r/e 10B wire 且逐 session prefix 方式提供，不含 seed、b/d、root/arm、schedule、evaluator 或 future packets。當前無 actor-only 衍生或額外執行。

## 下一決策

保留這個有真後果與自選 censored 觀測的資料取得工程及負策略結果，不新增 formal 信念欄位。更重要的是辨別何時 context 真有條件依賴、何時應共享，而不是硬把經驗切成越多欄、用單調時間加權或模擬頑固。原使用者心理構想（信念存續越久越難改變、突破後重組）仍未驗證；此案只處理穩定條件率，沒有變點、形成跨度、純時間或人格操作。若後續有真正不同合法 consumer/機制與新的反證，另行研究評估；本案不重跑、不換種、不以 pooled 平手或 context 失敗去擴大試驗。無任何正式能力升級或 HOLD 放行。
