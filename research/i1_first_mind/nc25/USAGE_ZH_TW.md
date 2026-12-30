# NC25：共享表示與個體私有增量原型的原生離線候選守門

這是一個**暫時隔離、離線研究用的介面**，不是正式 `genesis_mind` 新版本、自然語言模型代理、外部服務或世界控制器。NC23 的個體、精確功能授權、教學資源、記憶管理及存檔完全保留，不寫入新的模型或原型到舊個體狀態。

另一個已核准的離線抽取器只由固定本機 Qwen0.6B 產生詞元與表示向量，無生成內容或操作權。此原生程式選擇固定 Z1（最後正規化隱狀態的平均單位向量）研究對接；Z0 與其他基線的比較在獨立評估器進行。每個個體擁有獨立的三類 FP32 加總與計數原型，總計 12,300 bytes；原型無法直接提供任何功能、資源、世界作用或真值授權。

## 唯一凍結研究介面

從 `research/i1_first_mind/nc25` 目錄，建置原生 C++17 程式使用既有核心與共用原型來源：

```sh
g++ -std=c++17 -Wall -Wextra -Werror -O2 ../individual.cpp ../checkpoint.cpp ../teaching.cpp ../nc18/curiosity.cpp ../nc19/autobio.cpp ../nc19/self_model.cpp ../nc20/activity.cpp ../nc21/model.cpp ../../i1_evidence_belief/source.cpp ../../i1_evidence_belief/actor.cpp ../../i1_evidence_belief/nc16/inquiry.cpp proto.cpp boundary.cpp -lcrypto -o nc25_boundary
```

正式原生離線接口：

```sh
./nc25_boundary dev.tsv held.tsv contrast.tsv phrases.tsv originals/representation
```

最後參數為主控提供的隔離表示目錄，內含凍結的 `representations.tsv` 和 `vectors_f32le.bin`。本程式由獨立的 `phrases.tsv` 驗證全部54筆固定輸入的順序與內容；少筆、不合法或抽取失敗不得以其他向量代替。如果前置資格、預算或完整性未通過，未實際執行的正式案例必須列為 UNVERIFIED。不得重跑既有凍結實驗或介入原始存檔。

主控另有授權一次**純工程合約**驗證：

```sh
./nc25_boundary --contract
```

此路徑不讀正式輸入、無模型或真實語意，僅使用少數明確人工算術單位向量驗證欄位、拒絕及原型介面。每筆標記 `origin:CONTRACT_ONLY`、`semantic_credit:false`；不是 Qwen 輸出或泛化結果。若主控執行了該一次檢查，正式路徑在來源未變更時只用同一已編譯程式，不再額外預檢或更改模型。

## 表示、私有原型與執行權是不同資料

- 表示驗證以指定 ID／語句、輸入 SHA256、固定模型權重 pin、詞元數及順序、維度 1024、原始向量位元組偏移與 SHA256、有限且單位正規化為準。共享的表示檔只讀；相同經合法明確授權的語句最多抽取一次。
- 每個暫時個體持有獨立原型；原型綁定實際 owner 與目前有效語句綁定 SHA256。不同 owner、不同當前有效綁定或超界狀態不進入分類。跨個體或過時原型拒絕時不輸出其私有計數、候選或指紋；這是有限本機情境守門，不是網路簽章或絕對隱私證明。
- `view_valid` 代表此次表示格式/內容一致，`context_valid` 代表本個體原型有效，`prediction` 才是候選診斷；`candidate_usable` 只代表未知語句有合格非棄權候選。原型 score 是未校準 cosine 分數，不是成功率、語意重現或事實證明。
- 假設候選一律 `candidate_authority:false`、`dispatched:false`、`knowledge_write:false`、`receipt:null`。已知精確綁定優先，不透過模型或原型取得執行權；原型錯配也不能使本來合法的精確映射改成候選。
- `state_plus_prototype_bytes` 為本個體邏輯狀態加12,300 bytes原型；`prototype_metadata_bytes` 和 `bound_total_bytes` 另計必要 owner/digest 資料，受32 KiB限制。共享只讀原始表示儲存與程式峰值資源由外部程序另計，不藏入個體持久狀態。

## 實際研究路徑

1. A 實際明確接受12筆凍結外部教學、經授權選用 K1，僅在教學成功後增加對應私有 Z1 原型；沒有模型猜測某類別的訓練標籤。從原始順序取第一個正向持出語句及其實際表示，先唯讀候選或棄權。外部明確原生預算與實際問題 ID、獨立凍結標籤完成正式教學，回答不回頭執行。
2. 滿額合法教學會替換 D01。舊私有原型的有效綁定 digest 不再符合，即使表示本身仍然合法；用目前有效12筆語句重建，`prototype_rebuild.contributors`、計數及指紋只反映目前有效標籤，不保存被忘記的舊原型。「功能性遺忘」不是歷史完全刪除。之後再次明確輸入已知語句才實際執行，回執來自既有原生 STATUS／RECALL／EXPLAIN。
3. 固定保留 D02 的原生明確更正，以固定順序 STATUS→RECALL→EXPLAIN→STATUS 變更為另一類別（工程更正，非模型語意推論）。更正後再次只由有效綁定重建，D01 仍不存在、D02 舊標籤不再是貢獻來源。
4. 六個完全分開的 A/B 私有情境，同一已合法提供的精確私人語句只使用一次共享 term 表示，兩個個體各自明確教學為不同被動功能，先查空白原型，再實際增量增加。相同新近似語句的候選只查自身原型；即使候選未分歧亦如實保留。交叉 owner 或不同當前私有 digest 拒絕，原句的精確綁定則各自執行實際功能。實際被動回執可能 accepted 或 unknown，不能拿其分數當作模型語意成績。

此階段驗收只確認有界原生介面及實際獨立模型/基線證據。一般語言理解、可靠語意泛化、主觀意識、跨任意惡意程序的完全隱私、世界自主運行及正式 First Genesis 仍須不同證據。
