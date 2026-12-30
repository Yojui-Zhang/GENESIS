# NC20｜Persistent Autonomous Activity / First Mind Demo v0.4

主審 Codex v4.5 actual turn 01a2c7a4-f9b1-7fd2-95e2-baff86154fba；base db0d92f36c1fd5fa3753aa7506aab8092a61a70b。延伸同一原生個體，讓既有未完成需求能在合理事件後主動重新考慮， 無可行工作則等待。沒有新世界、背景服務、任意固定思考迴圈或虛構需求分數。通知 REPORT_READY 功能本輪暫不增加。

## 一次實際異步需求比較

獨立 AI 操作者在原始碼凍結後提交7個新繁中形式、30次實際順序需求、3種唯讀功能以及每形式固定 answer/decline 和0–3外部事件延遲。以真實事件編號而非 CPU 時間送達已付費問題。初始問題延遲2，使其他真實需求能在先前待答時到達。四個 fresh Actor 實際共120次需求、601列原生評估；B1/B3 同 FIFO 合併，不重跑重複組。未向 actor 預先提供未來詞或答案，回覆不自動重做原使用者輸入。全部預算4。實際後續功能均有內容 accepted，零錯誤派發。

| 策略 | 實際後續功能有效/30 | 當下未知 | 直接/自主舊需求提問 | 總提問/答覆 | 仍未解形式 |
|---|---:|---:|---:|---:|---:|
| B0 逐次觸發 | 15 | 15 | 4/0 | 4/4 | 3 |
| B1/B3 FIFO | 16 | 14 | 3/1 | 4/4 | 3 |
| B2 頻率 | 16 | 14 | 3/1 | 4/4 | 3 |
| B4 FAIR | 16 | 14 | 3/1 | 4/4 | 3 |

B1、B2、B4 實際選擇一致：各有一次未重新輸入原表達而自主向教師提問，且原觀察 seen/first_seen/last_seen/order 不增加；各34次合法事件喚醒=30需求+4實際答覆，其中3 WAIT_RESPONSE、25 WAIT_RESOURCE、5 QUIESCENT、1真正付費活動；無無效 apply、超額或重複提問。僅事件到來時重新判斷，停等不是每秒迴圈。B0無自主 wake（34跳過）。每組實際剩3未解形式，不偽造完成；主資料的拒答形式未被任何策略查詢，實際拒答/取消由原生負控驗證。各策略四問四答、尾段無待處理付費回覆，本群組未需要延展或捏造事件。

B0各問皆初見：從首次需求至提問 wait sum0；主動組 sum1/max1（自主舊需求等待1事件、平均每次0.25）。答覆等待總 B0=6/max3、主動組=3/max2。最長未解等待 B0=31、主動組=27（共同固定終點33）。這些是同固定序列的實際差異，不可外推一般重要性、飢餓或未來保證。

**機制+1個實際可用結果（15→16）且有真正舊需求自主處理，證明有限事件驅動閉環有作用；頻率/公平規則與簡單 FIFO 完全持平，沒有策略升級證據。** 保留機制，建議採較簡單 FIFO，拒絕複雜化與重複有利 cohort。

## 真實 native v0.4 個體持續活動控制

四個新原生程序，A1 64列、重開A/B 21列、JSON/繁中各25列，共135筆未篩選紀錄。真實 A 首問 q1 付1，另兩個表達仍待答而延後；教學 pending 時操作者合法初始化既有 NC16 AL12/AL14及 scoped goal/一次查證預算，活動自行選擇 VERIFY_GOAL，先提交再 actual H02→AL13，支持 I，仍保留 q1 pending，未消耗教學配額。這是既有查證整合反例，不重做文件研究或新世界。實際教師答 q1→WAIT_RESOURCE；查閱 activity status/needs/pending 不喚醒。明確 step 仍等待，沒有作用。使用者明確追加2機會（總<=4）觸發自主對原有 P2 的實際問題 q2，拒答後自動選 P3 q3，取消後 QUIESCENT 且不再追問。新 P4 無剩餘→等待，追加最後1次觸發原需求 q4，保存退出；真正新程序 restore A 預設活動暫停，舊 q4 失效、舊回覆拒絕，已確認取得及目標不重放，明確重啟 activity 又因預算0等待。B新建無A綁定/需求/來源，拒答A舊ID。A實際自主作用4（3舊需求請求 + 1合法VERIFY），教學 lifetime4，所有等待無費用/狀態變更/無限循環。真實中文和 JSONL 各25列，只規範化合法每程序 epoch 後全結構相同，中文 stderr實際呈現。

## 來源、輸出與資源

Source freeze7a74aa986abc8e3fe61d00c07928e75ad6b21989；independent frozen input e2eb0d111eb4b5d5c76229605cb05255360b0f91；raw c6b112884d8ae14daecd6d26fd0a0f6668b432b4。29+5+54 manifest；all8 stages/outer exit0；1184/1184 eval +120/120 native=1304/1304 fixed checks（非1304獨立認知實驗）。Eval SHA9486fe5e34050712950c5a6182e7e770d6fe81278f0ab6c4c6f4e1986290ed59；A1 acd9d4c83a2418e1f1b5c2f431dd43a67269449286105bb0cd979a6399074070；A2B b4f33c9393f22723a47808f0acbde5cd35cf7bf643b4d7cf3eb851218fed9970；JSON2606a88cc249dffa018cb599454e57b9ce0999e4d46140fd076158d428760848；human704eb9012b1f975c0472bafff2e9dfd19f35ddd73e67ae13fae0c8af59474bcd。CPU30.31s wall30.37s peakRSS188580KiB編譯器，CPU0/AS512MiB；raw2122262B，磁碟分配2248704B+來源155648B。Evaluator private peak6481B/self5378B/curiosity573B，最大活動決策375B；native private peak9717B/self2840B，持續活動狀態8B，低於32KiB/private、2KiB活動限。Schema4 checkpoint A1 6348B、復原後A6287B、B269B、雙模式863B各，低於64KiB。已實際編譯 Linux x86-64 native genesis_mind SHA4383783aeeac39204853b1f58272de2993c85a6e73df4e76263d87c282fd92a1。

## 可實際操作與限制

[繁中操作說明](USAGE_ZH_TW.md)，在此 nc20 資料夾內、同 es912 主機用新獨立狀態目錄（舊版本與原始測件不可覆寫）：

    mkdir -p "$HOME/GENESIS_MIND_DEMO_V04_STATE"
    ./originals/genesis_mind ../../i1_evidence_belief/sources "$HOME/GENESIS_MIND_DEMO_V04_STATE" --human > "$HOME/GENESIS_MIND_DEMO_V04_STATE/session.jsonl"

create A, curiosity on, curiosity budget 4, activity on，輸入未知詞與回覆 ID；可以看到實際未完成需求重新處理、等待與一次預算效果。activity status/needs/pending 唯讀，activity off 暫停。不是定時生命模擬，也沒有對外傳輸或未獲授權的物理作用。

限定事件驅動已觀察需求、自主合法求知、明確外部提供目標及資源，不是自行產生普遍長期目標、廣泛自主生活、語意/NLU、主觀意識或 First Mind/First Genesis 正式驗收。延遲為 AI 測試者明示固定事件序號，非人類盲試；資料尚不足證明頻率/等待時間選擇優勢或所有等待情況。未實測極限64、8次喚醒耗盡、多寫者/斷電/惡意重算完整性/舊格式實際遷移，主實驗沒有拒答/尾段新詢問；只如實保留原生負控。Root 最高限定工程收件建議 NC20_PERSISTENT_AUTONOMOUS_ACTIVITY_ENGINEERING_PASS；主審裁決策略及後續方向，NC21未放行。Main/AL-1.4/所有正式 HOLD/Gemini外傳限制維持不變。

## Three independent raw-only audits

三方唯讀核對29+5+54雜湊，獨立教師原始JSON→TSV及延遲完整不變，未重跑/重評。01 重新解碼五份實際 schema4 checkpoint SHA/length/欄位：A1 activity enabled ops4/spent4/obs4、3實際來源和效果、q4 pending；重開除新epoch、activity paused、真實q4 expired外保持自身有效狀態，A2再保存 ops4/obs4/evidence3 無重做；B新760B私人空白；兩模式保存完整相同（規範化實際 epoch）。02 從601列重建120需求、16個唯一付費ID和16份實際準時回覆、每個真實 observation/first_seen/last_seen。B0直接 e1→3、e3→4、e5→5、e6→9；主動三組 e1→3 後在e3真實回覆引發先前e2已知尚未解語句（first/last2、seen1、obs2）當場付費，原詞未重輸；另外 e3→4、e5→5 直接。所有策略下總63 accepted/57 unknown、零錯誤派發；三個 active 唯一自動時刻只有一個合法候選（FAIR age0），故無真正 age≥3 的辨別案例和策略優勢，不宣稱選擇最佳。03 重建68輸入命令/135原生列、27次合法喚醒/6包實際活動（A1 VERIFY+3舊需求、兩模式各1舊需求）、五次既有需求請求無虛增觀察、27次終端 wait 無狀態變動。三個真實來源逐位元 Git SHA/行/authority 相符，H02 AL13確認而q1仍待答；真實異步回覆、取消、拒絕、過期、重開、A/B隔離、CPU/資源均一致。兩種模式25列以實際動態epoch規範化後相同，human stderr25實際中文摘要。所有 raw grades1184+120。未實際測試容量64/單喚醒8上限極端、B自身重啟、舊schema拒絕/損毀、其他goal/真正多選擇飢餓與高齡公平界、外部OS tracing。保留有限結果而非普遍自主性。
