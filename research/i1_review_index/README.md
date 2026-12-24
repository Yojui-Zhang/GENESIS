# GENESIS I1 · 並行研究主控收件索引（2026-12-24）

**僅供主控審查，不是新研究、正式受理、治理修訂或合併提案。** 公開 main `37b04104a304abda0ef4ebd98a24772c01695122`；本次重新逐支核對 GitHub `ls-remote`、公開HEAD及原README。15個新研究分支、19個研究項（H/T/C/PE各2，餘各1）；不含已交回的 `dot/i1-evidence`、`dot/i1-first-mind`，也不把同根、配對、同源續件、解碼狀態當新增獨立樣本。下列是建議收件的**最低限度**，全部仍待主控裁決。每列連結釘定完整提交及原README（含預登、程式、結果、重現與成本），不要以分支名當作已採納。表中的「main」皆指上述精確SHA。

## 1. 研究分支收件清單

|研究／分支（皆加前綴 `dot/i1-`）|已核公開HEAD／原研究收據|基準、依賴|可採納的最小證據|須保留的負例／不放行|
|---|---|---|---|---|
|H01/H02 `private-history-01`|[38e9bdcc84f79f9fc62dd8ac71fbf458a395b249](https://github.com/Yojui-Zhang/GENESIS/blob/38e9bdcc84f79f9fc62dd8ac71fbf458a395b249/research/i1_private_history/README.md)|main；H02承接H01 `ea4f9fd839447d966604101f03dd3fe78a256e07`|H01：現P1只有11→12一筆本人尺，不能測早史；假設舊量，延續6/6、清空3/6，同資訊解析等價。H02：舊支撐一位元8/8，新配對要求三態；完整整數比較4001態為數學界。|同完整史後果相反，強制作答僅6/12正確；全保守解析棄答。固定支撐一位元捷徑8/9，不以已知碼本冒充學習。不新增真P1讀數或授權。|
|T01/T02 `private-history-transfer-01`|[4c70a8f4c28bc3f48503076f4ac3b7ceb525940b](https://github.com/Yojui-Zhang/GENESIS/blob/4c70a8f4c28bc3f48503076f4ac3b7ceb525940b/research/i1_private_history_transfer/README.md)|main；T02仅读T01 `9632ec7a6ed96e7d00a212af621812ce9aaa0f14` 四列|等費2幀，早尺tick5→9可在有限C/E目錄由2/4到4/4；T02同史強制50%仍可改變條件期望後悔（共同反射率、允同史共用公平幣時最壞期望後悔4.75 vs無史9.5）。|晚反射同全史不同後果，擴目錄4對2錯，解析2對4未知；共同先驗失效則原界失效；後悔與最壞總損失不同。0新真世界。|
|C1/C2 `private-history-critic-01`|[3d538e95684f3e8217a68bd92fa362ee9ab45341](https://github.com/Yojui-Zhang/GENESIS/blob/3d538e95684f3e8217a68bd92fa362ee9ab45341/research/i1_private_history_critic/README.md)|main；C2承接C1 `0665cc5501b967642ddfeda7ae609a316d3f38b7`|兩獨立等可靠讀正確率仍3/4；分歧才查第三讀27/32、查3/8，必扣首讀成本。|同費遮蔽無收益。C2單筆75%、兩兩獨立、全部可見三讀分布相同，事前購早讀淨+11/128 vs−1/128；缺分歧時與獨立結果的校準，不推真付費策略。|
|PE1/PE2 `policy-evaluation-01`|[512ca9614a4b639696bd3679b7158cf81f7f50de](https://github.com/Yojui-Zhang/GENESIS/blob/512ca9614a4b639696bd3679b7158cf81f7f50de/research/i1_policy_evaluation/README.md)|main；PE2承接PE1 `7b8d7827306d5ab69637ff779f4721c038ecb258`|政策收益先查作用支撐及獨立結果取得；未觀測收益以明示界而非猜填：固定例銳界[−1/4,+1/4]、另有完全正或完全負界。|PE1完整日誌相同、真新策略益±1/8；PE2作用真正隨機仍可因結果缺失得到相同已標校準、真益±1/8。不作用結果並非未做作用的反事實；不把已標分當全體。|
|SM01 `self-model-01`|[f152c156ce8c2255c0d1fb2f4fa224186311afde](https://github.com/Yojui-Zhang/GENESIS/blob/f152c156ce8c2255c0d1fb2f4fa224186311afde/research/i1_self_model/README.md)|main|4筆合成外生結果：不分版錯歸2，已證等價子域可轉2，事前影子或原凍函數同資訊重算正確歸屬4。|舊分不代表當前能力；變化分支仍2錯2棄、無真持出。不可用事後模型或撤源資料回填。|
|VR01 `versioned-residual-01`|[6ae027896e529a1bb8cdb598b9418b19eabbfdba](https://github.com/Yojui-Zhang/GENESIS/blob/6ae027896e529a1bb8cdb598b9418b19eabbfdba/research/i1_versioned_residual/README.md)|SM01|50拍原生與有理對照一致；版別分開保原發分、允合法新更新；原例換父t2混流.7475、隔離.5。|混流AE反而略佳，等價冷啟退步.625 vs.3775；雙體同X各學1（原單流只1），裸4208B。原one-instance-per-stream契約非現有bug，不直接接任意真模型。|
|VC01 `version-cut-atomicity-01`|[a70149d4736498a8c1974d0124d9aa13e768c69e](https://github.com/Yojui-Zhang/GENESIS/blob/a70149d4736498a8c1974d0124d9aa13e768c69e/research/i1_version_cut_atomicity/README.md)|SM01，與VR01兄弟|真原生雙體中第一學成、第二新非法origin拒；已知先成功時可僅更正後者續行。|共同切點並未回滾；重送先成功者拒。無未知結果／持久／並發共同交易證據。|
|VG01 `versioned-residual-guard-01`|[91a397c3c7917a45193f8794f3172ff1f118b42e](https://github.com/Yojui-Zhang/GENESIS/blob/91a397c3c7917a45193f8794f3172ff1f118b42e/research/i1_versioned_residual_guard/README.md)|VR01；另唯讀VC01，不合併其歷史|固定同流雙版stage，非法新origin整拍無發布；修正後合法舊/新各學一次，7拍同clean，4發2評1共享uncertain1缺。|pair4360B、stage同時8720B；共享時界可能保守錯拒新採樣，不證真身分、權利、持久原子或既有預算。|
|ET01 `equivalent-version-tag-01`|[5a850f7279a58acc9e6a073e7ef78c9a56b7cf73](https://github.com/Yojui-Zhang/GENESIS/blob/5a850f7279a58acc9e6a073e7ef78c9a56b7cf73/research/i1_equivalent_version_tag/README.md)|VG01（含VR01、SM01）；唯讀VC01|同一不可變完整運算＋合法同流，只換行政標籤：2112B、7拍同無標籤原生，4發2評分帳，AE.3775 vs冷啟.625。|有限值相同不能證父函數同；5前置/1原生拒；原生暫copy合4216B，未計真來源證明；非跨版共享/快取授權。|
|QC01 `query-consensus-01`|[9686e8aeaa9eb740f5509a076e1958905b6c8260](https://github.com/Yojui-Zhang/GENESIS/blob/9686e8aeaa9eb740f5509a076e1958905b6c8260/research/i1_query_consensus/README.md)|main|已知無噪固定族：全56假設過濾＝同資訊票差，4列中2對0錯2未知；局部共識不必等全局唯一。|域外規律同全訓練史卻錯1/1；原gated未知。LocalRecheck基礎UNKNOWN時合法receipt used+1而margin不變，不由此放寬M03/04。|
|BV01 `bounded-query-value-01`|[ac29670ed551c30da11a69c7244d60e19cbeaf71](https://github.com/Yojui-Zhang/GENESIS/blob/ac29670ed551c30da11a69c7244d60e19cbeaf71/research/i1_bounded_query_value/README.md)|main|真8B BoundedVotes兩根全256鍵視圖同而觀測順序不同；一次8B臨時預覽計逐出外部性。4回合淨30/費2 vs一律買26/4、略過28/0。|三臂同16對0錯4未知；域外錯尺仍買、淨2 vs7。無真任務權重/付費或學習優勢，不續噪聲與多步planner。|
|LB01 `local-recheck-budget-01`|[7936392ac2827c25581441e47bbd2c7c60262173](https://github.com/Yojui-Zhang/GENESIS/blob/7936392ac2827c25581441e47bbd2c7c60262173/research/i1_local_recheck_budget/README.md)|main|原LocalRecheck收到計數≠付費時計。完整12/12同；缺一站時同12付費原收到0 vs付費時計收9，假填false造錯信念。|原用量不能當真購次授權；已付與合法標記分帳。33B越32B原門，無不購收益、無真權威／異步；既有M04不改判。|
|LC01 `local-recheck-compact-01`|[6f1adf376165e403c5ef40b9e734a4c8bff9cc54](https://github.com/Yojui-Zhang/GENESIS/blob/6f1adf376165e403c5ef40b9e734a4c8bff9cc54/research/i1_local_recheck_compact/README.md)|LB01|唯一有界容量候選：29B凍base+3B=32B，1820 rank／139139規範表示、57步與33B參考等價；已付非法不學仍計費。|負零/非法rank/counter拒；表示域非每base可達、額外解碼暫存與運算未否決，沒有真caller、權限、異步交易或運作成本；絕非M04漏翻門已過或模型部署。|
|SRC-N01 `source-admission-01`|[c4f89ecad214e14a81ad45a0bf6d48b911c3be38](https://github.com/Yojui-Zhang/GENESIS/blob/c4f89ecad214e14a81ad45a0bf6d48b911c3be38/research/i1_source_admission/README.md)|main；舊287037b准入判準唯讀|3官源 metadata，0 READY；Bath柔性體先計畫＋實測張力＋獨立形態為最強線索。|官庫5路徑 vs論文6×3，未證何者缺/失敗及跨鐘採集可用；UR10e v3未證事前版本，DaRUS含先擬合再合成。不取原件或開任何gate。|
|SRC-A02 `source-actuation-02`|[faf5dba290b989dbe6b538266fd5f2d9a784e375](https://github.com/Yojui-Zhang/GENESIS/blob/faf5dba290b989dbe6b538266fd5f2d9a784e375/research/i1_source_actuation/README.md)|main；唯讀SRC-N01，不沿其分支|3新物理官源、0 READY；PACE參考對實測響應、載荷/PD軸及一公開故障，可作優先條件候補。|PACE 30/29非已核根，raw與fit格式/時序未核，API403不繞；NAD異步F/T與未來代理、Copper Rings缺逐事件時序。資料payload 0，不開gate。|

**共同回退：** 15支均為獨立公開 research 原件，可不採其HEAD，不須復原 main；保留原分支 SHA 供追溯。審閱鏈 **SM→VR→VG→ET**，VC是SM兄弟且VG唯讀引用；**LB→LC**；其餘從main起或同支題續。不要將ET/VG或LC祖先再次全支合併；若上游被否決，停其相應下游，保留其失敗。主控需採用時才逐項核對所需最小變更及回退，不採用不影響正式世界/權重。來源研究是排除及重查條件，不是模型評分。

## 2. 下一次有意義的 P1／First Mind 工作：只有三個新依賴

現行 [HANDOFF](../../HANDOFF.md)／[PROJECT_PLAN](../../PROJECT_PLAN.md)／[P1授權](../../docs/I1_AUTHORITY.md) 優先；**不重跑 P0、不執行 J2、不因研究數量升級**。現有真派送、ACK、3/60輪活程序通訊只屬限定工程；R18-D、A3、M04、L07等 HOLD、AL-1.4與MAB-1.1全維持。順序先權威、再合法觀測、才獨立後果及學習評測。以下三項是缺證條件，不是新的實驗許可。

1. **權威與實付／收件上限、真caller（先主控 P1 唯讀核對）。** 先依287037b、d9e6f14、3120237核規範請求鍵、同鍵異文、一次額度消耗、競爭換頭/版本互拒、逾期與撤權、提交未知的原鍵唯讀對帳；不以ACK、echo、cache、外部旗標、改key自授第二作用。主控相容裁決完成、合法本人新意圖閉環具可證入口之前停止。真付費查證須在既有權威內分清已付、已收、未收、無效及合法新結果（LB/LC）；固定4站12次才考慮LC的32B候選，仍需真接點、資源及原M04策略門；不能用core的used當購買額度，也不能引入第二可寫權威。
2. **同一個體合法較早感測、原發版本與採集身分。** 現11捕獲/12送達的單筆不是私史增益；若權威先允且研究可辨，主控另行登記同一人較早的一筆真正成功派送，保持當前可見量與對照成本，證它在作用前已可用、與持續機制相關。保留已發預測的版本/來源、採集與可用界、實體採集識別、所有適用域和撤權；不能由日誌、另一個體或未來真值補史。H/T/C用於先排除同史不可辨和讀時機/費錯誤；SM/VR/VC/VG/ET僅提供版別及排重反例；真不同父版不灌舊殘差，同一行政別名需可信的完整相同運算和合法狀態。沒有真caller及採集身份就不引入通用router。
3. **真實作用或合法獨立後果、完整缺測分母。** 先確定效用和同題強對照，區分既存標籤可合法獨立查證 vs 真作用反事實必需主控授權的適格新根/作用支撐；不做未授權干預。確有觀測與權威後，主控另案審查是否可凍本人合法再次作用與不作用對照、必要物理守恆及結果取得；完整發出、拒絕、不作用、缺測、獨立樣本、已評版本分帳。PE1/2界跨原門則留未知，不以猜缺測或增加同源樣本取代；若有據且同當前、不同私史能改選擇，才比較固定、同策略清空、同資訊解析與在線候選，按獨立根先預測後更新，保留反例和成本。無真新證據，停止而不是擴合成試件。

**資料線索仍不得開gate：** PACE優先留官庫小型run manifest、原始採集/可用/命令履行時鐘及失敗完整性；Bath需解官庫5/論文6路徑矛盾、同根需求與實測張力/獨立形態及雙鐘可用界。兩案僅可在主控另准元資料gate且新增合法證據時重查；不能為檢查先取整包、重試403、讀真值/正式holdout或由論文數字捏造split。資料准入與正式執行仍是兩次裁決。

## 3. 停止清單

不重新量測 H/T/C/PE 的同史反例、SM/VR/VC/VG/ET 的標籤或假設caller、QC/BV/LB/LC 的同域、同計數或更多噪聲/timing toy；以已封原始分母、精確SHA與重現入口供主控核查，不新增評分。舊 M05–K01、R14–18、P0、封存主評及 HOLD 依原交接繼續保留，不換名或重做。此索引未發現額外具正式原生使用端的獨立程式需求能跨過上述三個依賴；故只交本索引，待真證據，不另建框架。主控採納、否決或另准新步驟後，按相應依賴接續。
