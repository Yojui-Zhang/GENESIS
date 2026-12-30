# NC17｜First Mind Integration Demo v0.1

主審 es912 Codex v4.2（實際 turn 01a2c776-450a-7d52-8e22-a6ab8a4dd1f3）。第一個統一原生 C++17 個體整合原型，有限工程展示；不是正式 First Mind 驗收。未新增物理世界、語言模型、資料庫或網路服務。

## 實際整合成果

同一原生 process / IndividualSession 內透過單一 genesis_mind 入口整合穩定身分、私人 exact 語句綁定、真實確認經驗、NC15 已取得版本信念與 NC16 自主查證、目標及一次預算。讀取狀態/回憶/原因不製造新動作；經驗只存實際完成的確認收據。未重播舊 CLI，未從原始實驗日誌恢復狀態。

- 來源實作先凍結，再由未參與語彙實作的 AI Dot 獨立提供六個新繁體表達。五項私人綁定、其中一項明確修訂、兩項 recall 表達、未訓練近義改寫保持 UNKNOWN。既有詞衝突不覆寫。不同個體可給同一詞完全不同的操作定義。這是 EXPLICIT_GROUNDED_BINDING，與最簡單私人字典同資訊等效；不宣稱自然語言理解或未知句式泛化。
- A 起始無私人資料。透過操作者只取得 AL12/AL14，建立目標和一次預算，已教 VERIFY 語句引發真實 NC16 選擇：實際 commit H02/MISSING_LINK 先於來源取得，取得 AL13 後由 conflict/null→supported/I；產生第三筆實際確認經驗，預算0，後續回憶讀取該收據、說明真實理由。重複 VERIFY 拒絕、無新經驗或來源。
- A 保存後離開程序，另一全新程序 open A 恢復完整詞彙、正確版本引用及經驗序號3、目標 active/used/budget0，仍能用先前學到的詞回憶和解釋。先前自動查證不重做。顯式 STOP 產生第四筆確認活動，保存後再進行 B。新 B 無 A 詞、來源及經驗，初始同詞未知；另教為 STATUS 後只讀 B 自身。A/B 狀態分離。
- 3 組實際負控使用獨立複本：截斷 A 拒絕 payload length，翻位元 A 拒絕 SHA256，A 原件改名 B 拒絕 identity mismatch。合法 A/B 和負控檔位元在測試前後完全相同。另一新程序可正常開回 A，保留第四筆 STOP 及前三筆確認活動。未宣稱中斷寫入斷電、惡意重算 digest 或同時寫者安全。

## 實際驗收與資源

12 stage exits0 + outer exit0；37/37 預登外部固定檢查通過，涵蓋 I01–I15（不是37個獨立學習實驗）。6 次全新原生程序：A1 29 rows、A2/B 18、截斷/損毀/錯身份各3、合法 A 重開5，全部61行（含1預先 commit）。只有3筆實際證據取得，共92940B；2次明示+1自主，唯一自主成本1。A1實際確認3，包括2次取得和VERIFY，A2 STOP後4；B0確認來源和經驗。峰值私人邏輯6538B（A），正式 cap32KiB；A1 checkpoint4910B、A2 checkpoint4780B、B127B，均低於64KiB。CPU8.89s wall8.93s peak RSS176844KiB（編譯器），AS512MiB limit、CPU0；originals512042B，分配647168B 加五份來源155648B，共802816B，低於32MiB。單次凍結整合批次，不重跑。

Source freeze2edd4d12571bd9dafe21f1a84cd930d01ad475ef；independent input freeze0258874298bbacc8575dacbba9967704457c921b；raw9d0de709a6e1c7a9bd0a3447be2bb64d4b4a8c79。28+7+54條 manifest 可重驗。A1 stdout SHAed31249fbe039e75b27a65d9e82ef7b4a80921b045d536e05c8ba355dbd7363e（90501B）；A2/B stdout SHAafeef4a0e0ae388f807de95b3b9c2840f4350b4e04ef2313ef29a26c0662e630（67594B）；合法A重開 SHAca4c3c0f376f4cf4ae8786ecc09a9da979192a310e43075506466d37616addc0（24644B）。實際編譯的 Linux genesis_mind 269048B SHA4ee28f99bbbefb03167e06d844c64785f54c1cb824f9ac3fb83baf952831bdb1。有效 A1 checkpoint SHAa5d72209d8d30ac29c1aadf1688281e1954c489d0e8d2e04dbf1c545216fe639；A2=1b95320f2d4e45b5e635d603c489d12e4af957c7d1f54625211e4bc27279c345；B=c9730c121fdaf108b75018773cf0695b26fccddf0ccd7401625b9f817d1545d6。

## 可實際操作版本

參閱 USAGE_ZH_TW.md：原生程式可重新建置或在相同環境 es912 執行已凍結的 originals/genesis_mind。請另外建立專用空白 checkpoint dir（不要對 originals/state 實驗原件操作），例如研究目錄內：

    mkdir -p "$HOME/GENESIS_MIND_DEMO_STATE"
    ./originals/genesis_mind ../i1_evidence_belief/sources "$HOME/GENESIS_MIND_DEMO_STATE"

操作 create A 或 open A、teach "自行選擇的表達" RECALL、直接輸入該表達、save/close；來源目標示範詳操作文件和原始命令。現有輸出是可稽核 JSONL 研究介面而非美術 GUI、自然聊天或持續背景世界。

## 限制與下一步

保存的確定性、短程序間持續及兩個獨立個體是有界工程證據；不是生命記憶、自然語言、真正通用自學或自主意識。外部 AI 操作者才提供詞彙及目標，沒有自主產生目標或形成語言。只在原有正式文件例驗 NC16 查證，不能外推自然世界真值。未實測中途程序崩潰、pending checkpoint強攻、多寫者、容量邊界、惡意重算SHA、跨程序長時間演化；不宣稱認證保存或正式 Runtime 取代。所有正式 HOLD、main、AL-1.4 維持不變。Gemini 尚未傳送專案內容。最高限定收件建議 NC17_PERSISTENT_INDIVIDUAL_INTEGRATION_ENGINEERING_PASS，NC18 只依既有 Codex 實際明示裁決。

## Three independent original-only audits

三個 Dot 分別唯讀核對：01 包含完整 checkpoint binary 解碼、source/input/raw pins、六個獨立老師詞彙確實源碼凍結後才產生、A1/A2/B payload 每欄位對存檔列、兩次 A 新程序重開精確、3 負控的實際錯誤及5檔前後雜湊完全相同（B 新建隔離已證，B 另行 restart 未實測）。02 從61列重新建構私人字典、12次已綁定 raw dispatch、3個未綁定呼叫、4個實際確認功能、3次真實來源取得及1次前提交，自行重算所有私有邏輯位元組，A1峰6538、A2保存6499、B新301/一綁定372；未見額外操作。03 重新配對60輸入命令與61列原件、獨立 checkpoint decode、實際 raw source/原行與負控，並查核已編譯原生 binary 及可執行使用指引。三方結論一致，37/37 限定檢查，沒有重跑/重新評分實驗。來源復原與提交順序證據為實際輸出和程式原始碼，不是 syscall tracing。所有證據不外推主觀意識。
