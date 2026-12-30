# NC19｜Autobiographical Learning & Functional Self-Model / First Mind Demo v0.3

主審 Codex v4.4 actual turn 01a2c793-327b-7522-8c7a-80863b0f9ead；base d3e62443b8c805171c7655a8ea0925b2aa1ea929。沿用同一個原生 IndividualSession/genesis_mind；NC18 已凍結原件不動，新分支採初見提問 FIRST。新增有界自身學習經驗、實際功能結果與執行前能力判斷；不宣稱自我主觀意識。

## 真實自身經驗

自主未知需求、已提交問題/成本、真正回覆/拒絕/取消或有效期限終止更新關聯摘要；已確認更正保留舊新功能。每個需求最多一筆有界摘要，回覆就原問題更新，不偽造物理確認作用。既有 confirmed effects 保留，若無則 RECALL/EXPLAIN 可自實際已有學習摘要回傳內容。使用詞句與函數的實際統計只在 native execute 返還真正 receipt 後更新；未嘗試、成功、派發但未知、拒絕分開，前提、歷史及不確定分開。每次讀取不再建立新的學習摘要，無回憶遞迴膨脹。保留32條/8KiB新增上限，容量時有界丟棄，不整段清空私人知識。

## 實測結果：已固定分母的兩個部分

獨立未參與核心策略的 AI 操作者於來源凍結後提供6個全新繁體用語／20連續需求、3項實際唯讀功能（STATUS/RECALL/EXPLAIN）、固定教學回覆。主流同一 FIRST 個體，實際4請求4回答，8次需求當下未知（包含詢問，不算成功），後續12次真正呼叫皆 accepted，有可查閱內容；0錯誤派發。拒答形式未被主流查詢，另固定 native 真實拒答及修正。這是新整合確實產生可讀自身內容的有限證據，不把 NC18 舊 UNKNOWN 重新算成功。

**固定實際前提反例（獨立控制六次操作）**：空白個體直接 RECALL/EXPLAIN 真實 UNKNOWN；一次合法自主提問+真實教學回覆保存自身摘要後，兩項真正調用 accepted。另以現有明示 goal 狀態設定，實際 STOP confirmed accepted，再次 STOP 因當前目標已停止真實 rejected，非偽造或直接改寫歷史。後者可同時曾成功且當前前提不足。預測四個結果均在 native execute 前提交，實際一次操作后才更新 own counters。

| 對照 | 控制6次正確 | 控制錯誤自信 | 控制低估 | 控制不確定 | 新資料12次正確 | 新資料不確定 |
|---|---:|---:|---:|---:|---:|---:|
| B0 已知=成功 | 3 | 3 | 0 | 0 | 12 | 0 |
| B1 只看最近結果 | 0 | 1 | 2 | 3 | 9 | 3 |
| B2 當前可觀察前提 | 6 | 0 | 0 | 0 | 12 | 0 |
| B3 當前+歷史 | 6 | 0 | 0 | 0 | 12 | 0 |

新流與控制單獨計分；unknown prediction 不當成正確或錯誤。**B2/B3 完全持平，當前可觀察前提已足以決定此有限群組。保留自身歷史可追溯，不升級預測策略或加模型。** B1 真實展示過去失敗/成功皆不能取代目前前提；外部未來來源強行預測成功沒有證據但未在本批操作。未構造物理或自然世界，未重跑 NC16/18 舊資料。

## Native v0.3 實際可操作展示

4個新原生程序，A1 25列/A2+B 14列/JSON 15列/中文15列共69列。A自主未知→實際問題→回答 RECALL 後，learned/predict/capability/experience 只查閱未使用的詞；真正首次 RECALL 從自身學習摘要讀取有用內容，計數一次。下一個實際請求被拒答，隨後明確 correct 舊RECALL→新EXPLAIN、該詞新映射使用數歸零；下一次真實 EXPLAIN 成功，舊歷史保留。A真正保存退出，另一程序實際復原詞義、所有摘要、歷史及計數，後續新EXPLAIN成功計數增加；新B無A任何私人詞、摘要或歷史，遇相同詞只記自己當下的未知不執行。實際 read-only introspection 不產生新摘要；所有計數只在真實功能後更新。

JSONL 和 --human 模式兩個新程序各15列，獨立同樣的確定性操作與實際動態 ID；只規範化一次合法 epoch/ID 後，完整機器輸出狀態、預測、決策、收據完全一致，差異0。中文模式確實輸出簡潔繁體操作摘要（部分原始理由仍英文）至 stderr，stdout 保持原始可稽核 JSONL。不是語言模型或未知事實生成。

## 原件與資源

Source freeze8282aae7cd35c5d09f390c0f3aa81334d6246e；input freeze8f183d1adde8bc11b4e5535db31734dd2d62f1a8；raw27d6a7b1b7e82c957f03047ba3fb529adb69403b。28+5+54 manifest；8 stages及外層 exit0；251/251 eval +29/29 actual native檢查=280/280；96 evaluator rows/62017B SHA734bcd1334ed9df130b9ab70f284436deb85d5fb66c59c07303bbca5b5c2505b。A1 raw SHA81fad628a7548373e03bcec8bd651f4d46dac1ba5814c3d23011c5139af898ea，A2/B SHA52c5e43fc362eded7f31aa2d2e30dc2b3b382f68f7549dc161d1419598285696；JSON SHA6f87e299458574d42ab6a07a015d7661ee23f896229b71967a220185e52733cf，human SHA73df23974e174c98ad4408a5bf94b5283e03fa20b46d6311b7d82fb0d9e86d5b；實際中文 stderr已保存。CPU26.48s wall26.54s maxRSS188340KiB（編譯器），AS512MiB/CPU0；raw988953B，磁碟分配1122304B + inherited sources155648B。峰值 evaluator private3952B/new self3026B，native2053B/new1411B，模式1309B/new689B。v3 checkpoint A1/A2各866B、B441B、兩模式511B，低於64KiB。原生 Linux executable402360B SHA da43fab14d9dc54e118665bf5f0222a3029943b921f69283bb65efb6e94d7f9f。

## 操作與限制

參閱 [USAGE_ZH_TW.md](USAGE_ZH_TW.md)。在本 nc19 研究目錄與同一 es912 主機，可用全新專用狀態目錄，v1/v2舊原件不可覆寫：

    mkdir -p "$HOME/GENESIS_MIND_DEMO_V03_STATE"
    ./originals/genesis_mind ../../i1_evidence_belief/sources "$HOME/GENESIS_MIND_DEMO_V03_STATE" --human > "$HOME/GENESIS_MIND_DEMO_V03_STATE/session.jsonl"

中文輸出在終端，JSON 原件交由輸出檔；不加 --human 可直接觀看原始 JSONL。create A、curiosity on、curiosity budget 4、未知詞主動提問和 answer <id> RECALL、learned/predict RECALL/experience last；save close，重啟 open A。不要修改封存 originals/state。

限定 formal prior/current control、自身實際教學與短持久化，不是自主意識、通用自然語言、自主目標生成、長時間生命或 First Mind 正式通過。未實際驗證容量極限、跨程序過程中崩潰、惡意 checkpoint authentication、多寫者、舊schema遷移／實測拒絕、人類使用者或廣泛語意、一般實體世界。B3 不優於 B2，歷史主要可解釋。根據 Codex 指令不擴張詞彙/自述支線，下一輪將由主審正式規劃持續活動/需求與有限資源。Root 最高限定建議 NC19_AUTOBIOGRAPHICAL_FUNCTIONAL_SELF_MODEL_ENGINEERING_PASS；維持所有正式 HOLD/main/AL-1.4/Gemini外傳限制，NC20尚未放行。

## Three independent raw-only audits

三方分別重建、未重跑或重評。01 完整解碼五份實際 schema3 checkpoint 的 header/length/SHA/欄位；A1/A2 866B，A2 restore 除 fresh epoch 其他私有資料保存；B441B、雙模式各511B；28+5+54原件正確，25次唯讀內省不改狀態。02 從96行 evaluator 重建18個實際前預測/後receipt：控制6和新流12，B0合計15/18正確與3 false-confidence，B1 9/18、1 false、2 underestimate、6 uncertain；B2/B3 同資訊18/18。新流4次問答，12次真實 accepted（STATUS3、RECALL5、EXPLAIN4），8摘要/0 confirmed effect；控制1學習摘要+1真實STOP。無歷史預測優勢、不重估NC18。03 重建69原生列/60輸入，9實際操作皆先提交能力預測、一次真實receipt後更新；A1 function attempts STATUS/RECALL/EXPLAIN/VERIFY/STOP=1/1/2/0/0，A2=1/1/3/0/0，修正後詞成功使用1→2，B無A資料；兩種模式15列比較僅合法 epoch 正規化，狀態/決策/收據完全相同。中文 stderr 15列2027B為有意呈現非錯誤。三方一致；真正容量淘汰/計數飽和、schema3損毀及舊格式拒絕、B自身另次restart、v3 pending失效及外部VERIFY未在此次實測；保留源碼審查而不冒充驗證。全部原件保存。
