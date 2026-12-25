# DO-A01 · 非平穩真實互動的觀測序列來源准入

**預登，零資料檔請求，未見任何 trial/trajectory 樣本，沒有程式。** 2026-12-25，主控及三 Dot。新獨立研究分支 `dot/i1-dynamic-observation-admission-01` 自最新相關公開 `2f20adfb0b66141af776b77742dff0d337445fd8`；main／備份 `dot/backup-i1-20261225-1600` 仍 `fcbde6610abfccebcaf9d721c39286f4e956f990`，前案均保留。上一 [PF-M01](../i1_paid_feedback_memory/README.md) 只支持平穩分箱計數的有限表示，完整灰度對照與後段無私史基準更好；本案為真正不同的**環境隱狀態會變動**之已有公開人類互動，不重做前案面板，不補其負例。唯一決策：能否固定有先後契約、實際觀測與隱藏真值分離的非平穩序列，供另一次 I1 研究准入？這不是新受試者、物理試驗、學習或正式模型驗收。

## 來源／immutable manifest

Foucault, Weber & Hunt (2026), [Environmental dynamics shape human learning](https://doi.org/10.7554/eLife.110137)（[eLife 原作者方法及圖](https://elifesciences.org/reviewed-preprints/110137)）。作者資料 [behavioral data README](https://github.com/cedricfoucault/infer-pred/blob/79983ee498d4555f760271435656a5d2d811237c/data/README.md) 與 [LICENSE](https://github.com/cedricfoucault/infer-pred/blob/79983ee498d4555f760271435656a5d2d811237c/data/LICENSE) 明列 CC BY 4.0 行為資料授權，須引用此論文。僅 E1 change-point 環境；E2 random-walk 一律不取、不比較。本論文的成人類受試者結果不是 GENESIS 功能、人格、主觀意識或行為因果的證明。

- 來源 `cedricfoucault/infer-pred` 真 Git HEAD commit `79983ee498d4555f760271435656a5d2d811237c`；官方 immutable commit API 所列 root tree `5b58dafa276fff018dec5fa475a9f4ed5065b498`，exact tree遞迴 metadata 回覆 sha 相符且 nontruncated。早期 mutable branch tree endpoint 的表層 sha 與真 tree 未可對接，沒有據此抓資料；主控以一次 Git ref／immutable commit／真 tree 查清才凍結，不假設 branch ref 就是 tree ID。此 metadata 核對不使用任何 trial 內容。
- 說明文件指出每實驗 30 匿名參與者、每人15 blocks、每block100 trials；在獲准的 E1 tree metadata 唯讀核到30根×15＝450 個 E1 block 檔。固定選 **全部 30 個 E1 block-1**，每 root 唯一 pseudonymous folder 與 file ID 一致，exact selection pattern `data/change-point-env/sub-<ID>/infer-bet_sub-<ID>_block-1.json`。不以可讀性、分數或結果挑根、不抓整 repo 或其他 block／experiment。
- 已凍結 private metadata manifest 只含 repo, immutable commit, immutable tree, scope, 30個相對路徑＋Git blob SHA1＋精確 size，以及 README/LICENSE 的 metadata。manifest 5,674 bytes，SHA256 `28f497268810a273a6dad41e2973f7e06808742cfe930455a1a8ba2042c1de59`，30 個 raw 期望 200,040 bytes 總量，單件最小6,453／最大6,806 bytes。manifest/IDs/路徑逐項不在 Git／聊天輸出，僅此摘要、固定選取規則、commit/tree、數量及大小；可由同一官方 tree 重建核對。沒有讀取任何實際行為資料。

## 可得順序、完整性及變化門

作者方法：每次人先設圓周上的 paddle 位置與寬度，再呈現實現的 beam 位置和回饋，才開始下一次。E1 隱藏平均在不固定時機跳變、生成變異也可切換；人得到實驗說明及自己的視聽回饋，復原的 obs-only 模型**不是人類全部可見資訊**。paddle 是真人當時的已發生行動，不是候選模型可重新選擇的介入。按 API 資料契約（非逐筆 receipt/time）固定只認下列文檔 fields：

| 時點／欄位 | 用途 |
|---|---|
| `trialIdx` | 真試次索引，須每 block 100 個、原始序列正好 0..99，不以檔列號／排序推導送達 |
| `betloc`, `betwid` | 真人選擇在 beam 前；圓周角度、寬度60/120。僅觀察實際 action／完整性，未來 obs-only predictor 不得拿真人 action 當模型自身行動／特徵 |
| `obs` | 在該次真人選擇後揭示；未來 predictor 只可讀本 root 之前合法 obs，當次預報後才由 evaluator 評；不得偷當次或未來 |
| `hmean`, `hsd` | 隱狀態，始終 assessor-only，前者圓周角度、後者10/30。不得給 actor、選樣、選門檻或補造觀測 |
| `score`, `pounds` | 既有 block 結果／bonus；不是每次實收回條，inert 不擷取值、不輸出、不作策略評分 |

- 只允 30 個 manifest exact blobs 各一正常公開 HTTPS raw 請求，固定 commit 之官方 `raw.githubusercontent.com/cedricfoucault/infer-pred/<commit>/<path>`。不登入、不改授權、不替代端點、不繞限制或重試。manifest SHA及 private 權限先核，只依固定 root path pattern（非取答案）、每個 root 唯一、每個 blob 唯一且 size 在上限內。每請求最多8KiB／短 timeout≤10秒，同時最多4個固定批次請求；任何 HTTP/redirect/encoding/byte cap／摘要／資源失敗停止後續批次，記已發請求、已完成完整、失敗及未取（含同批在途）全分母，不改名續抓。每件 exact size、官方 Git blob SHA1 = SHA1(`b'blob '+ASCII(len)+單一 NUL byte（0x00）+raw`)，另算 SHA256；前置 metadata 責任已釘住，未取得原件前不報資料合格。
- 一次只作安全 JSON（UTF-8，拒 duplicate key、非有限值及不明欄；不執行任何內容、不取作者程式）。明示資料鍵須與作者說明相符，未知身份欄／多義 schema 即停，不猜語意。每件6個必要 arrays 恰100等長、trialIdx 精確0..99（整數）、`betloc,obs,hmean` 皆為有限 numeric（非 Boolean）且在作者0–360度範圍內、width∈{60,120}、hsd∈{10,30}；score/pounds 只辨明已知鍵存在，不採其數值。個別匿名列、path、真人收益不入交接；公開只存全30根（或缺失）、3,000試次預期與實得、欄位／數值／序號／缺漏異常總數、原始尺寸與 private manifest+取得完整原件的 aggregate digest。沒有 per-root private 欄位也不能靠同名補併。
- **非平穩檢查僅 assessor**：在 completeness 通過後，固定算各 root 99 個相鄰 `hmean` 圓周變化（0與360同一角）及 `hsd` 類別變化的總次數、同一轉移中兩者是否同時變化的總次數、各至少一次變化的根數；三千 observations，不新增識別訊息，也不按變化、誤差或成績挑樣。沒有相關變化只是本面板非平穩效力未證（不怪資料錯），會取消相應後續宣稱；不另抓 block2 補足。不生成預報、診斷模型、支付效益、個人行為或跨 E1/E2 研究分數。

**准入判定**：來源許可／manifest hash／30個完整官方 blob／欄位和3000試次按協議均核實，只可稱「出版協議層之非平穩互動資料」在指定條件下可另審後續的 obs-only chronological forecast。不能宣稱逐人成功送達、時間戳、物理自主作用、兩種動態轉移、更改自己政策的反事實效益或 First Mind/Genesis。缺欄、缺時序／資料權利或不相符的任何根保留失敗全分母，不填漏值、踢根、擴樣或改模型。

## 反方、資源、退出

科學反方以官方 metadata 確認此機制不同於 PF-M01 的平穩分箱及既有合成研究；技術反方原先優先建議 Nassar 2019 的 CC0 兩環境 MAT 行為檔，但壓縮／解析格式複雜，需另立資料門。主控本輪只採此精確 JSON 來源，先單一 E1 首 block、避免擴成大矩陣，也不取 Nassar／E2／整 repo。實作反方限制 obs-only actor，不能把真人行動／隱狀態和人全部資訊誤認為可交付的模型私史。後續若有研究價值仍須另行預登、防止 prior/teacher leakage，這輪沒有任何候選或正式程式。

單次有界取得＋解析，單 CPU、**全部含網路等待 ≤90 秒、max4 正常並行、8 MiB 暫存上限**（manifest/下載/raw 封存/摘要/資源／收據及 launcher 全計），每件≤8192B，已凍結總200040B。只用現有標準庫、安全 JSON；不裝依賴、不開 Git clone、資料庫／VM/GPU/J2、其他研究者實驗、模型訓練或正式架構。僅原件與門檻全過才許在本機新 private scratch 0700、檔0600 獨占保留已 SHA 核實的30 raw與 private digest manifest；供明確另行批准的後續研究同 hash reuse，**不入 Git、不重抓**。任一未准入原件不保留逐人資料，僅交 aggregate failure/availability counts/status/hash receipts。未過不改入口/取樣/timeout 或重新下載。先送預登與另立程式封版給主控、兩位獨立同儕；未獲最終放行不請求任何 raw。AL-1.4、MAB、P1／ENV-AC02／所有 HOLD 不變。

**預資料獨立反審澄清（沒有取得任何 raw 或試次真值）。** Gemini 獨立文字回覆實際退出0；提醒 block1 不等於平穩或未受教學的人類起始狀態、真人還看到得失與寬度，obs-only 只屬受限資訊；角度／時序／sentinel／共享觀測序列未核之前不能宣稱可用。若未來做預報，採固定簡單規則以避 LLM 預訓練記憶資料泄漏風險，正常 CC BY attribution 保留。主控接受上述限制、不接受重試；本輪只新增一個事前 aggregate 完整性檢查：用各 100 個 obs 的精確數值序列（無四捨五入、去等值小數尾零、圓周僅360→0），私下算序列摘要並統計不同摘要數、重複組數、涉入根數及最大組；同樣由 assessor 查 100 個 (`hmean`,`hsd`) 精確配對序列的重複數、涉入根數及最大組。只輸出這些數量、不輸出逐根摘要、角度、排程或 path/ID。不把唯一 pseudonym 或每人檔案視作獨立環境樣本；若有共享 obs 序列，根級等權泛化主張不得准入（除非另立事前可證偽的 cluster-split 方案）；若只隱狀態排程共享，也必須明示可能的共因並限制主張。不得按結果改根、跳過重複、改配對或增加 E2／block。

**事前技術安全覆審（凍結9acf774，仍未請求／讀取 raw）：** \`score\`/\`pounds\` 僅核作者所述 scalar 為有限 numeric（非 Boolean），不輸出／利用其值。全30件 exact Git blob 核完後、切入任何 JSON trial 解析前先釘逐件 SHA256，公開只留 ordered digest 的 aggregate SHA，private index 使用同組摘要。批次 progress 中未確認數是已排程的在途上界，遭強制中止時其中實際發出／完成未知，不能當精確 HTTP 次數。外層 launcher 必用新 private scratch 0700、單 CPU、90s、檔案與總空間8 MiB 限制，帶狀態／time／stdout／stderr／aggregate checkpoint；只在 exit0、final receipt 可解析、stage complete、admitted_protocol_source 與 private_verified_source_retained 均真時保留自建 verified-source 目錄。其他情況 fail-stop，必只清除本次新建的該 cache 內固定名 block-01..30.json／index.json（不碰原私人 metadata／舊資料），留下所有已核的聚合收據；不加抓、不重跑。

## 唯一執行 · 雜湊全過，schema 未准入

預登 `07bc73bdb501322aa44101fa436c46b464f888a4`／反審 `9c18c8a390a06eff1c89804d214e40a38032a4b6`；程式 `9acf774`、最終安全澄清 `1a79d864601658846ef05c00aa462c1c165c8018`（執行程式 SHA256 `b4b7fca64c41519470b076d8568b9410462036ae74d340879dd7dfbe4613c998`）。兩位獨立 Dot 審封版及主控一次放行，僅此唯一 acquisition。聚合原件先提交 `c8a27c1a0527f13b8f905d0a02bfd0cf52aa8beb`，原始匿名 JSON、逐件路徑／溯源 ID 未公開。

| 門／實際分母 | 結果 |
|---|---|
| 固定30根首 block | 30 scheduled / 30 completed / 30 HTTP200；0未取、0在途未確認、0 fetch failures；全30 Git blob SHA1及精確 size 通過，總200,040 B |
| 先於解析的 ordered raw SHA256 manifest digest | `d19d8be3c52fc01676de526c3ae718989e27851783841b05f215cb505bc812e4` |
| schema | **STOP：unknown/missing block fields**（第一個 block 進入欄位門即失敗，0 個 block 通過；3,000 個預期 trial 均未能核准） |
| 角度／trialIdx、mean/variance 變化、共用 obs 或 hidden schedule 檢查 | **未執行、未知**，不記作0變化或0重複 |
| 個體預報／判斷／行為效果 | 未執行、無模型／評分分母 |
| 來源原件私有保留 | 否，失敗 launcher fail-stop 無 raw cache，未留逐行內容 |

這只表示此釘住的原件**未符合事前嚴格 schema 假設**（可能包裝或欄位文件不完整，未定位，不能聲稱公開資料造假、亂序或模型失敗）。沒有用未來真值猜欄位、顯示不明欄、改 parser、重選 root 或下載另一次。故不放行觀測序列預報，所有動態、區間、個體獨立性及模型效益問題仍未知。此案證據層是 metadata 與完整抓取的 Git 摘要，沒有原始試次可用性。若日後有全新、可核對的文件與另行批准源，才能再審；本面板結案、不得變相重開補考。原架構與所有 HOLD 不變。

唯一[失敗聚合收據](observed/receipt.json) SHA256 `8e81ac3957ba8d42affbe65984df66d38bfc3d421069478e13a2b4cfc4fc820f`，[取得進度收據](observed/progress.json) `5f98cb8c2954827cf77ace5528145553d8819482029bdc8ed7c16e63253b7b13`，最後 stage=schema／[外層 rc](launcher/outer_rc.txt)=1，[時間資源](launcher/time.txt) 6.04s、CPU0、RSS42,444 KiB（非暫存）。本案 scratch apparent10,092B／allocated24,576B，加既有私有 metadata manifest 5,674B／allocated8,192B；實行完全未超90s/8MiB。stdout/stderr 為 launcher 原樣保存。GitHub 僅公開聚合完整性、失敗點與預登方法；依 CC BY4.0 引用 Foucault, Weber & Hunt (2026) [DOI 10.7554/eLife.110137](https://doi.org/10.7554/eLife.110137) 與上述 immutable 官方 data 載明來源。不因剩餘資源重試。**DO-A01 停損結案。**
