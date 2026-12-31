# GENESIS 開發準備度｜從精確映射走向有證據的關係與組合

**研究方向評估，不是架構修改或實驗放行。** 基準 `3c8d0db633db265284ca6b39a5a94975bca6df3a`（NC32），指定主審 Codex v5.8。此文件僅以現有程式與歷史留存證據判斷下一個可改變實作決策的最小缺口；未編譯、未執行模型/實驗、未生成輸入或新世界資料。AL-1.4、正式驗收、P1/J2 等 HOLD、main 均維持不變。NC32 Research Preview 是實際可操作候選，不是 First Mind 成立證明；人的 FM-R2 使用仍未取得，不能由 Dot 代作。

## 一、目前準備度（六個問題）

### 1. 現在真的只會把語句映射成操作嗎？

就 **目前正常 NC32 可執行檔的語句入口** 而言，主要是：個體自己的 UTF-8 精確 `Binding{phrase,op,uses,successes,unresolved,last_used,protected}`，不是語意解析器。`fm17::lookup` 逐字比對已教過的完整詞句；`encounter(NEVER)` 對新需求只紀錄觀察/保留未知，不猜操作、不自動補工作；`Owner::submit` 對已知映射才排隊，`Owner::step` 實際執行 STATUS/RECALL/EXPLAIN 或取得真實待教學 ID。三種被動功能有各自原生能力，回傳 UNKNOWN 也是合理結果，不會因映射存在而憑空有知識/經驗。可持續性、學習授權、缺口、修正、排隊、過期、身分與檢查點不是單純字典，但**它們不會自行產生新的組合式語意**。

來源：[individual.hpp](../../research/i1_first_mind/individual.hpp)、[teaching.cpp](../../research/i1_first_mind/teaching.cpp)、[curiosity.cpp](../../research/i1_first_mind/nc18/curiosity.cpp)、[NC32 controller.cpp](../../research/i1_first_mind/nc32/controller.cpp)、[runtime.cpp](../../research/i1_first_mind/nc32/runtime.cpp)、[NC32 RESULT](../../research/i1_first_mind/nc32/RESULT.md)。NC32 的八組獨立 AI 操作者案例實際 136 指令、22 活動（18 WORK，其中 17 accepted/1 truthful UNKNOWN、4 TEACH），兩次真重啟、兩個獨立個體可對同一詞句保有不同映射。容量控制 24 WORK 嘗試**全部 UNKNOWN、0 有效工作**，不能宣稱會無中生有回答。它驗證操作、權限與具體狀態，不驗證跨句理解或人類接受度。

### 2. 專案內是否已存在關係、概念、知識，而不只字典？

有，卻是不同階段的**獨立有限候選**，並非都接入 NC32 正常入口。不可把研究分支的能力清單相加就宣告成一顆大腦。

| 實際結構／來源 | 已證明的功能 | 未證明或限制 |
|---|---|---|
| [NC06 Memory/OwnEvent](../../research/i1_native_recall/memory.hpp)、[recall_types.hpp](../../research/i1_native_recall/recall_types.hpp) | 本人實際相鄰回條、時序、可選的確認方向、動作、維持/供給/延續標籤；定長 1/4/16 歷史的有限查詢 | 不是通用事件知識圖，意圖與事實不同，遺失資訊不能當負例；NC05 原始 41 次實際關聯中 H13 的方向與全部理由未證實 |
| [NC07 ConceptBook](../../research/i1_native_concept/concept.hpp)、[concept_types.hpp](../../research/i1_native_concept/concept_types.hpp) | 每人自己的有限 106 個一元 equality/negation 候選、8 個 concept×16 marks、外部原始/有效教學標籤、支持/否定/未知/矛盾、單次明確修正；固定一條實際生命回條的概念區分與主動問答 | **沒有一般二元關係（x 與 y）、可自由成長的概念網或學來的組合文法**。NC07 同資訊窮舉平手；NC08 M1 壓縮證據與 raw16 完全同效果但 2.42× 記憶，拒絕；NC09 R4 與較簡單 R3 平手，拒絕；NC10 goal 兩案皆 partial；NC11 有已承諾本機選擇，NC12 修正影響不等於教師真理（保留 guard/UNKNOWN） |
| [NC15 evidence.hpp](../../research/i1_evidence_belief/evidence.hpp)、[actor.cpp](../../research/i1_evidence_belief/actor.cpp)、[NC16 inquiry.hpp](../../research/i1_evidence_belief/nc16/inquiry.hpp) | 真正已取得原文、SHA、source revision、scope/key/value、formal version/supersedes、觀測次序，能查歷史、限定權威關係；實際 AL1.2→AL1.3→AL1.4 改信念，重讀 AL1.2 不倒退，計畫範圍不改架構範圍。NC16 真實缺失鏈查證有效但各 B1–B4 完全平手 | 這是有明示規範規則的證據帳本，不是任意關係語意或世界真值；NC15 同權威矛盾、循環、NC16 多缺口等仍未驗證。 NC32 正常入口不放行 VERIFY/source/world，不能宣稱已接通該能力 |
| [NC21 model.hpp](../../research/i1_first_mind/nc21/model.hpp)、[NC25 proto.hpp](../../research/i1_first_mind/nc25/proto.hpp) | 私有詞句/標籤、雜湊字元特徵/訓練參數、共用固定表徵加私有 prototype；從**現存**有效映射重建，錯身分/舊 digest 預測拒收、候選不具執行權 | 分類器輸出三個操作候選，不是概念、主詞謂詞、關係或一般理解；共享向量不等同共享私有知識 |
| [NC32 individual/checkpoint/controller](../../research/i1_first_mind/individual.hpp) | 私人教學、需要、學習摘要、實際功能歷史及合法排隊的持續性；可用同款正常入口獨立兩個身份 | 無自動生命世界、未觀察到的事件或生成知識，不是長期自主的文化/語言演化 |

證據來源：[NC05](../../research/i1_native_experience/RESULT.md)、[NC07](../../research/i1_native_concept/RESULT.md)、[NC08](../../research/i1_continuous_concept/RESULT.md)、[NC09](../../research/i1_selective_memory/RESULT.md)、[NC10](../../research/i1_goal_concept/RESULT.md)、[NC11](../../research/i1_standing_choice/RESULT.md)、[NC12](../../research/i1_belief_revision/RESULT.md)、[NC15](../../research/i1_evidence_belief/RESULT.md)、[NC16](../../research/i1_evidence_belief/nc16/RESULT.md)。這些結果各自固定範圍，不能將原先 artificial teacher 標籤或 Global world summary 注入個體以充作自然學習。

### 3. 目前能否把已學事物重組，理解未教過的新組合？

分三個層次：

- **有限結構已能重用**。FL01 真實 20 個 stdlib 運算、8/8 未見輸入預測及 4/4 預承諾的雙操作（兩種固定排列），兩歧義案停在 UNKNOWN；已知雙工具族的一次探詢更便宜，最強同資訊解析法平手。FL02 真實 20 個選定 `stable_partition` 等操作、8/8、4 個有用問題/4 次合理略過，.875 與最強同資訊解析法相同。它們沒有學會任意程式、自然語言或一般關係。兩族已停損，不能再堆排列、查詢或規則來充作進步。已核對歷史結案索引 `9d079ef181bbc3944ec4e9f8e9b1f809a6290434`、`392ce967a67c1c01ffd40ab9c82acf3de39bdca0`；其實際留存分支：[FL01](https://github.com/Yojui-Zhang/GENESIS/blob/7abf54b5de45abe36408c002013f9e96c143b071/research/i1_function_learning/RESULT.md)、[FL02](https://github.com/Yojui-Zhang/GENESIS/blob/d5b0b3daf7dfd6898db189379ad2f6de797ba939/research/i1_active_function_learning/RESULT.md)。本機目前未有兩舊 freeze 的直接 Git 物件，不將索引當成新讀取或重跑原件。
- **一元概念及正式關係**已有有限可移用能力（NC07 某些未標籤已觀察事件；NC15/16 version chain），但尚無由個體使用多個學過的關係、對兩個或多個新的合法實例組合作結論的正常入口；NC07 的 `Predicate` 和 `ask(memory,token,tick)` 對單一 OwnEvent，沒有二元參數。沒有證據表示將上述名詞連起來即得到新知識。
- **自由自然語言的相似句、否定、歧義、語境**尚不可靠。NC21 N=12 softmax accepted correct4/24、錯正1、負樣本誤接收4/12，macro-F1 .2000 輸最簡中心 .3651（拒絕/接受率的取捨）；一個有重疊詞的「先別告訴我…」否定被錯接收。NC24 Qwen3-0.6B 完成74個候選/37對，有一個 held、12 contrasts及 native boundary 未實際完成；觀測前綴 private accepted correct11/24、錯正10、負接收7，未達必要門檻；CPU硬限停止，不能把缺筆當失敗或成功。NC25 不再跑 LLM head，54 真實輸入/108 vectors；P4 contextual 4/18 accepted correct、F1 .317460、0/12 負誤接收但 26/30 abstain，仍敗於 sparse token .438672；P3/P4 的六組單一類別私有 contrast 只是隔離和增量，不是通用分類。**不得把共享模型當成已解語意，或把機率/相似度當授權**。來源：[NC21](../../research/i1_first_mind/nc21/RESULT.md)、[NC24](../../research/i1_first_mind/nc24/RESULT.md)、[NC25](../../research/i1_first_mind/nc25/RESULT.md)。

### 4. 研究壽命上限與正式核心安全邊界如何區分？

NC32 每個體實際 24 活動/48 觀察、queue6、整個候選明確授權4、每人可用1、一次 run≤16、最多2人、Own32KiB/管理8KiB/共用2KiB/外層 checkpoint256KiB，是**這個研究候選的有效停損**，比 native renewable lifetime16/available4/activity64 更窄；不能擴充為永久人格/生物能量機制，也不能因使用者要長壽就解除。NC22 K0/K1/K2 既有實際反例（K1 重教擠掉仍有用的舊項，K2 未使用新映射連續遭逐出）證明固定記憶淘汰不是永久解；NC23 總資源12且相同供給下 R1/R3 47/72 useful、R2 39/72，較多問不能當成功；明確 grant 是操作者有限授權，不是世界能量或自動再生。NC31 12 真實跨程序重啟、C1/C2 同合法狀態，C0 若未過期則一致，實際舊授權過期令 C2 少1 valid work。NC32 同一合法存檔續接不重置（選擇較早歷史備份後開新程序無全域 high-water 防護），不能宣稱崩潰/斷電/敵對並行安全。來源：[NC22](../../research/i1_first_mind/nc22/RESULT.md)、[NC23](../../research/i1_first_mind/nc23/RESULT.md)、[NC31](../../research/i1_first_mind/nc31/RESULT.md)、[NC32 CONTRACT](../../research/i1_first_mind/nc32/CONTRACT.md)。

**不應鬆動的界線**是正式世界權威、本人可觀測資料與唯一可執行授權的分離、原始版本/時序/身分/回條、未確認或缺失不猜真、活動提交前授權、實際收據才證實作用，以及正式 milestone/HOLD：[AL-1.4](../ARCHITECTURE_LOCK.md)、[I1_AUTHORITY](../I1_AUTHORITY.md)。從數字小的研究 cap 成長為可長期用的個體，要依實際需求另測容量、有效保留、成本、負例；不允許改變權威、單一交易核心、解除 real DB/J2/IPC 或自動回填。帶著舊全域檔重建「授權」並不合法。主觀意識、社會、文明標準不能用壽命、時間、參數量或自述代替。

### 5. 能否使用成熟/本機方法縮短研發？應選哪種？

下列是同一缺口「從自己確實取得的有限事實學會可重用的關係，對未教過的構造作可核對的判斷」之四條路比較，不是四條派工：

| 路徑 | 可利用前成果 | 成本／反例 | 目前裁決 |
|---|---|---|---|
| **符號**（typed values、有限候選、精確三值邏輯、版本／因果引用） | NC07/NC15/FL 同資訊限定結構、實際教學與更正 | 語義範圍窄；文法/operators 是明示的，不能冒稱它自創；同資訊解析法可能完全相等 | 優先取最小可核對型別及直接解析，不新增大圖庫、規則引擎、資料庫 |
| **共享神經網路**（LLM/J(E)PA/embedding 作候選特徵） | NC21/24/25 已有本機候選表徵/權重 | 否定/歧義反例、資源不足、P4 低 coverage；世界模型與語意能力不能從供應商或大參數推定，亦無可靠預設情境轉移 | 不重跑、調參、下載模型或引入 shared head；須另外證明實際有需要、測得超最強簡基準且符合授權 |
| **私有+共享混合** | NC25 真實私有增量、重建有效標籤、拒錯 context/digest；NC32 身分隔離 | 六 pairs 單類別對照不能證明一般 private transfer；維護、重啟與新模型效應成本未證；共用不能寫別人記憶 | 只重用候選/隔離界面作未來選擇，現在不啟用模型 |
| **實際結果導向**（以 lawful receipt/事實/反例學，不預設成功） | NC13 真做 stdlib/zlib 讀寫驗證；NC26–28 實際觀察、讀取、後果；NC31 真重啟 | 需有效來源、效應的前後連結、控制與成本；不等於主動物理世界或主觀經驗 | 本輪與純符號組合：**只有一個**小研究候選，使用已有實際 receipt 作概念關係的符號教學，不新增模型或世界 |

必須保留已測負例防止重複研究：NC13 全55個真檔實際 roundtrip，固定 DENSE 已等於 oracle bytes（130824），沒有再學壓縮策略的 headroom；NC26 complete 16-cell memory 與 exact lookup 同樣 30/30 present，common-success moves 無改善；NC27 B4 動態 reweight 354/480 vs 最近 exemplar B2 350/480，不達 +5pp 且共成功移動較差；NC28 實際 workspace cost 支持有限收益（保留合併有真非零分支，也有零/負分支），cache family 已結案；NC29 工作優先 B2 265 valid vs B4 248，NC30 分配 B0/B1/B2 497、B3 498，複雜化不達閾值。生命資料 [i1_life_read](../../research/i1_life_read/README.md) 的 E120/E121 無同當前異歷史的識別性，E126 41/41 可用上一拍+當前重現側查時機，歷史消融分歧仍無未選實際後果；不能回填反事實、再延長同類關卡，或宣稱老記憶無用/必要。參照 [NC13](../../research/i1_independent_operation/RESULT.md)、[NC26](../../research/i1_first_mind/nc26/RESULT.md)、[NC27](../../research/i1_first_mind/nc27/RESULT.md)、[NC28](../../research/i1_first_mind/nc28/RESULT.md)、[NC29](../../research/i1_first_mind/nc29/RESULT.md)、[NC30](../../research/i1_first_mind/nc30/RESULT.md)。

### 6. 最小可反證的實驗應證明甚麼（只推薦下述一項）？

**候選：已觀測回條的私有關係命名 + 未見組合查詢（暫名 REL-C1，紙上設計，未放行）。**

目的不是提升壓縮策略、背誦未知詞句或把自然語言從幾條規則拼出來。它直接針對一個可用於 First Mind 的功能差異：如果個體只會 exact phrase→op，未教過「比較自己已見兩個結果」的組合一定未知；如果它能在實際回條上從少量明確教學中獲取一個有出處的**二元關係**，就可針對新 operands 與未教過的 typed compound query 提出可辨真偽/未知的答案。日後這可成為正常介面的唯讀「比較我的實際經驗」能力，與 NC32 的單一 operation、NC07 的單事件查詢、FL01/02 的有限函數執行、NC13 已關閉的 codec 選擇完全不同。**若主審找不到可接收這種 evidence-backed query 的實際使用需求（例如既有 `experience/why` 的下一項具體比較需求），本案就 DEFER；不另立工程 模組。** 即使所得與直接解析法平手，真正改變的決定是擴展可引用的**資料型別/語義入口**而非升級學習器；採用最小解析法，不能用平手理由再創造模型或策略研究。

#### 真實來源及准入 A（不重新執行）

- 只讀固定 NC13 原件 commit `aa3e2aa543386e7a8df8abfa5dcf4d7cb93759c3`，`research/i1_independent_operation/originals/benchmark.stdout` SHA256 `0687b857f63de675b59d4337b96164622c76a45ee1edcef4739d8742e7597b1d` 及原始 corpus/source manifests。實際 `genesis_nc13::Receipt`（[operation.hpp](../../research/i1_independent_operation/operation.hpp)）包含 `op,input_bytes,output_bytes,roundtrip_verified,ok` 和成本。**只選 B5 的 `actual_receipt`**，即已實際選定執行並驗證的結果。B3/B6 與 evaluator `oracle` 所有 arms、feature predictions、filename/path、source family、judge label、未到達回條不給候選。它不是 NC32 個體過去真實世界記憶的恢復，而是獨立只讀研究會話接收已驗實的歷史操作結果。以來源引用/順序做外部 custody，不能使學習器看見答案。所有 codec、資料、樣本與既有模型不重新執行。
- 固定原始 train36 的前8則作開發/教學，原始 cross Markdown7 作 held（按實際既定順序）；same-domain12 不用作本研究樣本，未見的新查詢、未具名的 actual receipt handles。A 驗證正確 source SHA、單一 B5 責任、實際 `ok && roundtrip`、非零輸入、原有 split/family disjoint 且沒有把同一來源重用當獨立資料。原始 record 有 3 個演算法欄與 Oracle 不等於每個個體看過所有資料。若這些證明缺失則 `SOURCE_UNQUALIFIED`；若首8沒有足夠的實際 equal/strict unequal 配對，或 held 1..3、4..6 任一固定三元組非三個相異比例，則 `INSUFFICIENT_DISCRIMINATION`；禁改成其他群、加人工案例或重抽種子。A 只驗實原件與關係正負 headroom，不執行學習器或 codec；若 source/read-only custody 不成立停止，不自行增加世界試驗。

#### 最小關係表示、對照與 held-out

- 借用 NC07 的有限候選淘汰及原始/有效教學 mark 思路（**現有 ConceptBook 不是二元，禁止佯裝已有**），研究局部僅需 6 比較關係 `{<,≤,=,≠,≥,>}` 的 bitmask。兩實例的實際可驗比例以 unsigned 64-bit exact cross-product `output_x*input_y` vs `output_y*input_x` 比較（原先 bytes≤256KiB，A 另檢查實際輸出上限以排除溢位）；metadata 不作 feature，缺一有效已取得事實即 UNKNOWN，不能把 `!ok` 或未觀測的 receipt 當完整反證。每個關係名任意外部明示 token（由獨立教師在 source freeze 後固定；不從 token 拼寫、模型或數值閾值推斷），範圍限定此實際資料型別。
- 教師只各給 3 個實際開發配對之 yes/no：確定性先取首 equal pair、首 strict unequal pair、後者反序，皆已到達本會話。兩 token 的實際教學定義分別為嚴格較低比例、非嚴格不高於。Learner 不接收語意名字/規則、只見 opaque token、兩實際 receipt、教學 labels。保存 source handles 與有效 mark，不接受事後偽造答案。以所有相容候選一致方 supported/denied、不一致 UNKNOWN、沒有相容候選 CONTRADICTION；不得憑高信心補值。
- B0 全句/全 tuple exact lookup（僅已教 tuple、未見一律 UNKNOWN），B1 最近標籤（同資料簡單弱對照），B2 最強同資訊直接列舉六比較 predicate＋顯式 AND 真值；B2 與這個小候選在可識別情況下預期同樣結果。另列全部固定常值/unknown 的診斷分母，不把 UNKNOWN 記為 correctness。所有對照同一個別樣本、同一實際看到的 receipts、同一 labels 與 query，不給候選額外 outcome、無模型或 learned-op authority。B2 若已達相同能力即取 B2；不再比較位元集合、神經網路或新圖存儲。
- Held `h1..h6` 為兩個相異的固定 3-receipt clusters（1..3,4..6），各在六個有方向 ordered pairs 上同時測兩已學 token，共24個前所未教新 tuple，正/負預期各12；兩群全部六種排列分別形成 `ALL(r(a,b),s(b,c))` 共12個新組合，無 compound labels、預期正2/負10。`ALL` 是顯式 typed operator，不冒充語言生成；各原子真值按獨立相容關係核定，合取依三值保守規則，矛盾明示，不能用合成分數冒充外部語意。讀取 query 只取已到達合法本人 handle；h7 尚未到達時用 opaque 已請求 handle 做一個 UNKNOWN 前控，實際合法讀入第7則後同查詢再判，不能偷看未到達資料。精確原子/組合 answer 在新 labels/後續觀察前輸出，保留全部正/負/未知，不以新 query 改教師資料。
- 反例/修正工程控制單列、不增加上述分母：①同一已觀測開發 receipt 自比較的 `=` 及嚴格/非嚴格差異，不當新獨立樣本；②成對反序/混合比較反例（已有正式 held pairs）；③未知 token、未取得 h7、錯身分、未知非空 receipt 資料一律不授權；④另外一個同開發來源 fresh book 的人工**錯教**一則，原證據不變，顯示當時 hypothesis 與實際矛盾/誤判而後單次明確修正成原本 true label，原始/有效 mark 可核、先前答案不可回寫、後續查詢重算，第二次修正拒絕（若當前資料不足以核真，保持 UNKNOWN）。這是明示 teacher-error control，非世界變化、非自主真理修正實驗。無新的生理/心理規則。

#### 預登記的 metrics、停止與回退

- 限定功能門檻：24 held atomic、12 held compound 每一個都須對其預先凍結的可確定結果給正確 definite 答案，zero wrong definite/false acceptance；兩個真 compound 必須真正作答（否則全 abstain/常否定不可過）；沒有 compound labels、沒有 held lookup matches；unknown/foreign/correction/no-retro 控制正確；逐一保存整個分母、狀態與真正 receipts，分開 supported/denied/unknown/contradiction、成本及教學次數。每群內配對不是獨立樣本；這是有限歷史真實操作回條的結構泛化，一次限定工程/功能差異，沒有統計的跨語言、人類或新感知世界泛化結論。若候選不優於 B0 的未教組合，或 B2 正確而候選錯，拒絕候選，不調參/替換 relation 或重跑；若 B2 同等，保留最簡可用結構，**不是策略/智能突破**。若没有明確受益 consumer，連 B2 整合也 DEFER。
- C++17 最小研究局部獨立路徑（只有實際 receipt 標準型別、兩 token, 16 receipt slots, max6 pair marks/token, bitset 和一種顯式 ALL grammar，嚴禁改 existing core/checkpoint/UI、複製 actor/world authority）；Own 新增邏輯持久≤2KiB，若日後整合須仍符合原 32KiB 總限；CPU單核累積≤120s、wall≤180s、AS≤256MiB、raw≤2MiB、一次來源 A/一次凍結 native/grade、全部雜湊/實際行序與不良結果提交獨立分支。沒有 codec/物理呼叫、GPU/網路、資料庫、IPC、費用、環境改變或自動作業。各 owner/session 不能重用對方的 raw receipts 或完整學過關係。A 不過就保留停止理由；本文件、架構和先前 NC32 不改。只請同一主審 Codex 裁決是否值得實作及其 resource/authorization，**目前僅紙上推薦**，不自動成立 NC33 / FM-R1 / FM-R2，也不允許直接接入世界作用。

## 二、回到最終目標：交流不等於文化或自主意識

目前的教學 token、精確語句、分類標籤、私有知識與資源問答，都是**外部教導且預先定義好的溝通介面**；兩個獨立個體同一語句不同映射，只證明可維持不同個體的經驗/規則，並未自然創造社會語言。REL-C1 的 typed relation、ALL 語法一樣有明定教學/操作語法。不能把它叫作自然演生文字、共識、人格、歷史或意識。遠期使用者的文化紀錄願景需要世界自身合法事件與後果、個體之間無預教語義的長期各自學習、可持續且共享可讀的紀錄約定、代際持續性、與無溝通或固定規則對照；這是原 AL-1.4 研究目標，不是一個目前現成技術或可單題宣告完成的驗收。本輪只補足可觀測認知功能的真正缺口，不因最終願景引入更多現成模型、擬真渲染或自稱主觀意識。
