# RD01｜RLC01 提議來源與身分恢復准入

01 → 中央 Dot，dot/rd01-mind-integration，genesis-cloud-rd01。預登草案，未實作、未驗證。已公開原件的工程反證，無盲評、學習或新物理結果。五臂與純重啟暫緩。

**決策**　若快取型別與範圍正確，仍可能把送出提議時的庫存錯讀成結算後的庫存。先驗能否僅按截至切點的本人收據重建快取並拒絕矛盾候選，再決定是否保留此准入條件。只檢查資料，不恢復活權限、不新建 checkpoint。

## 固定輸入

- Aggregate／回退點 `7bccbbd5d51461bff8a86d90dbcdcc1f3bd2f501`。依 [RLC01 RESULT](../i2_recycled_lifecycle/RESULT.md) 的 SHA-256 及 [policy.py](../i2_recycled_lifecycle/policy.py) 的 propose、consume 語義。只讀文字，不載入專案。
- 唯一原始輸入由宿主唯讀取下列 Git 物件，或使用中央已備妥的同雜湊唯讀副本。只取該檔，不合併 raw 祖先、不另存備份、不取網路資料。

```sh
GIT_NO_LAZY_FETCH=1 git -c protocol.allow=never show 758ed9f1c6cc9d768658174a42e28381eb090d9b:research/i2_recycled_lifecycle/originals/actual.log
```

Git blob `dfa3a3cceccd09d04560f9ad3227b0309d52a602`，128091 bytes，SHA-256 `4e6b5aa92ea6e64b57b87e6fe1e1637abbf0df200c7a9b24d592b07967a62cb4`。先驗整檔再解析。104 行含首行 BOUNDARY、末行 peak_rss_kib，中間 102 行 UTF-8 JSON，每行含換行最多 4494 bytes。拒重鍵、非有限數、錯型（布林不可當整數）與重複事件定位。以 k、r、t 及適用的 id 定位，行號僅供複核。

## 最小讀取器

標準庫單次順讀，兩根 early、late 分開。僅以 mount.p、precommit.p/action、commit.p[id]、private_after.private[id] 交叉核對本人記錄。每根 A/B 各由 t0 INIT 起，t1–8 逐步驗相同 id、連續 tick、前包等於當步提議來源、動作等於回條 previous，私史等於掛載包加已收到的逐筆回條。完整包比對 id、tick、alive、reserve、pose、velocity、local_stock、ray、previous、outcome、amount。只取已結算 pending=null 的切點，禁止讀未來提案作恢復輸入。

1. 各切點從本人 history 找最後一筆 previous=BIRTH 的 j。無提議才允許 last_offer_stock=null；有則須等於 history[j−1].local_stock（整數 0 至 2），並核對該次 precommit.p。created 等於截至此時是否已有本人 CREATED。來源不足不得以結果、另一人或全局池量補值。
2. 主例 early t4 A（原件第 24、27、28 行）從 t3 池1送出 BIRTH，回條 UNMATCHED、池0、餘8、ray14、靜止、created=false。先封定來源1與准入判斷。以原策略紙算剩4步、所需8、近距離、池量已變，故選 BIRTH。僅此後比對第 29–30 行 t5 A/B 實際 BIRTH 及 A forecast.last_offer_stock=1、changed_since_offer=true。錯用結果0會使 A 選 H，這是反事實。當前資訊對照把快取清為 null 同樣選 BIRTH，故行動吻合不足以證明恢復正確或記憶必要。late t8 後無下一筆，維持未知。
3. 身分只做同切點靜態核對。early t5 commit.l.registry 的 C（parents=[A,B]）須滿足 born = mount.t = mount.p.tick = private_after.private.C.history[0].tick = 5，empty_before=true，唯一首包為本人 INIT，當步無 C 提案或結算。late 無 C。各根 t1 retired.tombstone 與 D 終端 EXPIRED 對齊，之後每筆 commit.l.registry 保留唯一同值 D（death=1，reserve/body 於帳中均0）。自 marker_removed 起 early t3、late t7 至 t8，commit.s 不含 D。t1 後無 D 活體提案、回條或私史更新。這些是防錯條件，未發現原件已有此類缺陷。

## 固定分母與判定

原件 2 根 × 8 步，16 組 commit/private_after，7 掛載、37 對預提交與本人回條（A/B 32、D 2、C 3）。A/B 共32個快取切點，22 個無提議、10 個有提議史，實際 BIRTH 來源共4筆（early A t4、A/B t5、late A t8）。另報主例1組兩筆下一提案、C 首掛1、D 終端2、移除後墓碑8個切點。各層分列，不相加作獨立樣本。

通過原件完整性後，逐一在獨立記憶體投影只改一處，直接交語義檢查，不以檔案摘要失配代替負控。原件與其餘欄位不動。

|案例|唯一變動|必要判定|
|---|---|---|
|1|early t4 A last_offer_stock 改0|REJECT 來源錯置|
|2|同處改 null|REJECT 遺失已知提議|
|3|early t5 登記 C.born 改4|REJECT 首掛時間不符|
|4|late t7 刪除登記 D|REJECT 墓碑缺失|
|5|early t4 A 准入輸入遮去 t3 本人來源包及其等價副本|UNKNOWN 缺來源，禁止回填或放行|

原件全符、4/4 指定原因拒絕、1/1 缺證封閉且主例吻合才保留窄規則。資料不可得、雜湊不符或不完整即停，報 UNKNOWN；已知矛盾、漏拒、誤拒、錯因或使用未來答案即 FAIL。逐項列符合、拒絕、未知、失敗、跳過及未測，未完成項留原分母。不得調門檻、補跑或推論崩潰恢復、持久授權及正式能力。

## 成本與交回

中央先推送預登，再另授權候選讀取器、凍結與一次驗證。沿既有隔離 runner，單 CPU，整批含預檢與收尾硬限25秒，AS 512 MiB、NPROC 0、無 core／socket，輸入唯讀，每檔 ≤512 KiB、全部輸出 ≤1 MiB，僅輸出定長摘要與差異定位（含錯誤及宿主紀錄預限合計128 KiB）。記實際耗時、RSS、各檔與總位元組及退出碼。無法事前守界即停。零新增世界步、查詢或虛擬扣費。禁止重播、P1/J2、實庫、IPC、GPU、部署、代理複製及主機設定變動。正式架構、驗收、HOLD、main 維持原狀。
