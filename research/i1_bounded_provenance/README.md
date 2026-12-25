# BP01 · 遺忘來源根時，能否繼續把新回條當獨立證據？

**預登記，未執行。** 2026-12-25，Dot 主控及三 Dot：公開 BASE `fcbde6610abfccebcaf9d721c39286f4e956f990`，新獨立分支 `dot/i1-bounded-provenance-01`，GitHub 回退點 `dot/backup-i1-20261225-1600` 同一 SHA。既有 codec 結案 `c0c89fec41d2551ac60f5574ed3ca8071b9cc860` 不匯入、重開或擴樣。唯一決策：有限私有來源記憶能否安全沿用「歷史累積 odds＋見過的根去重」？若不行，判斷嚴格拒絕和耦合逐出的不同語意；不做另一個查詢分數。

## 原件、重疊與先驗

原 `genesis_lite/world/identity_belief.py::evidence_history`（BASE SHA256 `bc774d4cb98228a9494fd5c9af91b265cd6458f283014ae280c5a9b2755f8604`）：每個有來源根的 Boolean cue 首次加入 `±ln(.9/.1)`，`seen={}` 保存所有根及 cue 副本；完全等值的同根不再投票，已知同根異值報錯，根 None 不投票。實際離線 caller 是 `scripts/study_counterevidence.py::replay`，`tests/test_counterevidence.py`。原函數不保證來源真實獨立，也**未承諾有界持續使用**，故此不是已存在的功能 bug。原函數和既有 `decide(..., defer=.2)` 作實際黑箱參照，不重寫作 oracle。

- C9/R4L 比較長度3的 ABC/ABB、隱藏複製及漂移；R4N/C11 是同根複製與來源類別推測；R5F 是封包、記憶數量／實際成本，不是保留累積來源時的無限去重；BV01 是逐出造成的查詢收益，並非舊證據仍在 posterior 的 double-count；VG01 的已授權單調取得水位不能直接套在任意字串 root。近期 [C3 選擇性讀取 cc10c86](https://github.com/Yojui-Zhang/GENESIS/tree/cc10c86/research/i1_binding_read) 也不涵蓋根逐出後新舊不可辨。AL-1.4 §5.7、§9、§10 仍要求個體來源依賴、合法可取得觀測及未知。
- 主控、科學反方、技術反方與 Gemini 的共同反對：刪根不刪其累積項後，miss 不是 novelty 證明；只相信新 ID 不保證獨立；合法根的時鐘／完整外部索引不可免費取得。Gemini 指出有限已知 universe 可用位集合、一些固定門檻與單調吸收決策不需完全 membership；不能把 exact membership 下界當成所有認知策略下界。它建議耦合逐出與封閉，兩者都需明確犧牲語意。反方是選題依據，不是測件證明。
- CPython 3.12.2、NumPy 2.1.3 已查版本而未進入試件；原函數以本分支檔案直接載入，僅 CPU。測件 root 皆為一字元中性鍵，cue 為單元素 Boolean。其有限字母表只方便重現碰撞，不讓候選偷用已知全集或世界稽核。可靠度 .9、相加 log odds 是原研究假設，不是輸入根真實獨立的證明。

## 凍結五個前綴與對照

全部共用先驗 log odds=0。符號表示實際交付的 Boolean cue（+ True／− False）；所有真值／來源等同性僅依指定回條。每根第1到4筆、及正負分叉各自重放原件前綴：

| 固定序列 | 第 1–4 筆 | 第5筆 | 原件預期 |
|---|---|---|---|
| P+ | A+, B−, C−, D+ | A+ | .5 → .5，同根複本、不再投票、未知 |
| Q+ | E+, B−, C−, D+ | A+ | .5 → .9，合法新根、答+ |
| P− | A+, B−, C−, D+ | A− | .5 → 同根異值報錯 |
| Q− | E+, B−, C−, D+ | A− | .5 → .1，合法新根、答− |
| 短控制 | A+, A+, None−, A− | （無） | .9 → .9 → .9 → 已知衝突報錯 |

共 24 次輸入／臂（四個 5 筆、一个 4 筆），配對共享兩個長前綴，不是獨立樣本、也沒有實際真值標籤。每序新建狀態。不允許任意增加前綴或改 K。

四臂：

1. **原件完整 cumulative**，真正呼叫 `evidence_history` 與 `decide`；裁判根會員狀態只用來辨認原回條連貫、對照真實函數輸出，不能給其他臂。
2. **naive** K=2 最近接受的新根 / cue；與現存相同 key 不再投票（不刷新順序），現存 key 異 cue 報錯，None 不投票。對不在窗口的 key 新增 vote 到**人生累積** odds，滿則逐最早 key、保留舊 odds。第4筆後 P/Q 同樣根槽 C−,D+，odds=0；第5筆 A+ 都變 .9（P+ 錯去重）；A− 都變 .1（P− 錯接受本應衝突的舊根）。這是待反證的 compression，不是正式候選。
3. **封閉 exact-prefix** K=2。保留最初兩個可去重根及其 cue、prefix odds、sealed 布林；首次未見根而槽滿即拒絕、不新增、不逐出，鎖 sealed。已保留鍵等值 no-op、異值報錯；None no-op。sealed 後陌生根一律 `unresolved_novelty`（不是已證重複）。未封前回報 exact prefix posterior；封後**人生累積信念輸出 UNKNOWN，無 lifetime posterior**，仍另列 prefix posterior 作稽核。P/Q 第3筆首次 overflow，第4筆拒陌生，第5筆 P+ 正確認得舊根、Q+ 不得再認定新，P− 拒衝突、Q− 仍未知。此策略明確失去新根保留／累積延續，不報精確人生 posterior。
4. **coupled rolling window** 同 K=2、同 naive 鍵逐出次序，但逐根同時移除其似然項，只回報 prior＋當前兩槽項的 `window posterior`，不得冒作人生 cumulative。第4筆 C−,D+ 的窗口 .5；第5筆 A+ 兩者皆 .987804878… (=81/82，D+,A+)，A− 兩者皆 .5；P− 的舊衝突已忘而接受進窗口，無法抵禦遺忘後重播將較新相反證據逐出。這是窗口語意的限制，而非窗口內 duplicate count。

## 判準、下界與退出

每回條記 actor 可見本根 cue；狀態原件參照、兩槽摘要、是否新增／忽略／未可證新／已知衝突、退休的根與 contribution，posterior 類型與有效範圍、實際 `decide` 結果。封閉後輸出未知而非從舊 posterior 推定。根槽數不超 K；累積 odds 為固定數值欄，封閉旗標為固定狀態；這不是 Python RSS 或任意字串長度的記憶上界。逐筆輸出、小表及資源保留，無獨立分數／因果 learning／真的來源信任／First Mind 宣稱。數值參照與固定預期在絕對誤差 1e−12 內；各控制若失效、槽超量、sealed 接納未知根或對外宣告 exact lifetime、rolling 在窗口重複計票或未移除 retired contribution，立即停止並保存失敗，不加迭代。若碰撞成立，只否決 naive lifetime compression；兩安全語意各自保留為限縮對照，不選「哪個比較聰明」，不更動正式程式。

**解析下界（非額外實驗）：** 若 universe 有 N 個合法鍵、任選 m 個歷史根皆回同一 +，且要求之後每個任意合法鍵都能精確辨明「首次」或「已見」及保留全部歷史證據，則在此前綴後至少有 `C(N,m)` 可區分內部狀態（任兩不同集合取對稱差的下一根，必須給不同 novelty），即 ≥ceil(log2 C(N,m)) membership bits。累積 odds、m 均相同不能單獨判別。只有在上述精確 membership 需求下成立：已知有限 N 可用 bitset，固定閾值的部分吸收決策可有較小狀態；無 false-negative 的近似會員也可能誤拒真新根。此下界不證明任一有限狀態決策均失效，根不同也不表示真的獨立。若日後有經驗證單調取得序號或外部當權來源契約，可另審；本題不借入這些資訊。

**資源與停損**：一個主試驗，程式另行凍結、兩位同儕覆核後才允許一次實跑。單 CPU（現有環境，NumPy 單緒）90 秒、暫存/收據 8 MiB、禁止寫 bytecode，輸出固定新目錄、有確定 record×byte 上限；報 RSS 另計。無新來源採集／DB／VM／P0／J2／世界寫入／訓練／外部權限／正式主線改動。若任何根／語意、錯因或控制不成立，僅保留它，不另做新樣本或改容量。將已限定的決策直接交回主控；除非同份收據中有會影響採納的實質未明，主題不續跑。
