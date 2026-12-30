# NC18｜Self-Initiated Grounded Learning / First Mind Demo v0.2

主審 Codex v4.3 actual turn 01a2c785-5210-77d0-af9a-8b199806b227；base ba85d8a8743428125b06276db4438c851fb92805。沿用同一 IndividualSession、exact binding 與原生 genesis_mind，新增有限私人未知需求、一次待答、固定求知預算、合法回覆及跨程序失效。未新增模型、獨立 Actor、世界、網路或服務。

## 一次實際連續需求實驗

由未參與求知策略實作的獨立 AI Dot 在源碼凍結後提供8新繁體詞組、30連續需求、3種操作意圖及固定即時回覆；6種可答、2種一次性拒答。輸入順序與標籤原封保存，沒有依策略結果挑選/修改。五個各自 fresh Actor 共150次需求；327行 actual evaluator JSONL。全部共用四次求知預算和相同真實需求。回覆只有在實際 request 後才交給個體，不會執行當前需求；日後遇同一詞才實際呼叫既有 STATUS/RECALL/EXPLAIN。

| 策略 | 正確後續功能派發/30 | 實際 accepted 功能 | 內容 UNKNOWN（已正確派發） | 需求呈現時仍未知 | 請求/答覆 | 錯誤派發 |
|---|---:|---:|---:|---:|---:|---:|
| B0 不問 | 0 | 0 | 0 | 30 | 0/0 | 0 |
| B1 初見詢問 | 16 | 8 | 8 | 14 | 4/4 | 0 |
| B2 二次詢問 | 11 | 4 | 7 | 19 | 4/4 | 0 |
| B3 保留兩次預算 | 13 | 5 | 8 | 17 | 4/4 | 0 |
| B4 同資訊簡單保留規則 | 13 | 5 | 8 | 17 | 4/4 | 0 |

所有教學請求不算功能完成。全部 active 策略確實取得4個綁定且後續使用；可答形式中得失取決於固定順序；兩個拒答形式在主實驗剛好均未被任何策略查詢，不能把拒答風險視為實際主效用證據，另有真實原生 CLI 拒答控制。空白個體沒有預造自身經驗或理由，RECALL/EXPLAIN 實際呼叫但缺少內容時回 UNKNOWN；不是成功功能結果。皆無確認作用/資料來源新增（被比較的功能均唯讀）。首次已解決形式4個/策略，首次遇見→首次正確派發 lag sum B1=31、B2=48、B3/B4=37；實際答覆→首次派發 lag sum 31、31、32、32（需求事件差）。B0沒有解決形式。

**結論：B1 在此固定 cohort 最佳，16 次正確派發已達事後放寬上界16；B3/B4 完全持平且較差，不能聲稱自適應策略優越。** 事後外部 upper bound 為可答形式四個最大 (occurrences−1) 之和，不供 actor，不是實際運行 oracle 或未來保證。本輪證明「個體發起並接受明確教學」能改變後續實際活動，不能推論未知需求分布的一般最佳策略。保留負結果，不新增有利資料或策略；建議主審考慮採 B1 低複雜度，現有 demo 照凍結 B3 規則不事後改動。

## 實際 native v0.2 互動和回覆邊界

同一 genesis_mind 操作者只設定 curiosity on/budget 4 及顯式輸入未知詞。實際兩個新程序、23+18=41行：A 實際自主發起4個不同 ID，首個請求得到明確 STATUS 教學；待回覆重複出現 DEFER 無額外收費，錯 ID/重複回答拒絕。接受回答只建立綁定、不補執行；下一次同詞實際 STATUS accepted。第二請求真實 decline、不形成綁定/負面標籤；第三在二次觀測請求後 cancel，不退費；第四二次請求後保存待答，spent4/remaining0。退出後新程序真正 restore A，已學詞仍可用，第四待答成 expired，舊 ID 拒絕，不自動重問或重收費。B 新建空白，對 A 舊 ID 拒絕；同一詞仍未知，B 用自己的預算發起新 ID，明確 cancel。沒有跨個體資料或未授權操作，全部主案例 L01–L12 對應實測。沒有宣稱跨程序 epoch 是密碼學認證或網路授權。

## 資源、原件和操作

Source freeze5951b0bdc61d6015e1efdcfd0f3aa81334d6246e；input freezeedf38f5fa129e3bd33820648a6fecc434366a98e；raw f5c79af8738e0b789605633ea7486b9568f6b642。26+5+44 manifest。8 stages 與外層皆 exit0；646/646 外部 eval +25/25 原生互動=671/671 預登固定檢查，不等於671次獨立認知實驗。Eval stdout327 rows/187886B SHAefa22e18b9cce7dce2fd0b2ac2f1c8a1befdbf8f8a3a30c11856171199437ca0；CLI A1 SHA62a8f740fb22f7df9956c9d74c9cc2118e3fdd73f59619d6755068f59899e0f5（23行20005B）；A2/B SHA908be5090b6ffae60956056d898d9aa016b2824586607e6dc9ca805b6f8a2d2c（18行13733B）。CPU20.58s wall20.62s peakRSS181272KiB編譯器；CPU0/AS512MiB，raw879443B，磁碟分配978944B+source155648B。主實驗私人峰1337B、求知1036B；CLI私人峰911B、求知545B。Checkpoint v2 A1 pending378B、A2 expired321B、B200B，均低於64KiB；NC17 v1 原件/branch不變，v2明確拒絕不相容舊格式，不聲稱 v1 遷移驗證。原生執行檔 Linux x86-64 318432B SHA78cba84e5d5ab8c25fdf8dd4d91084097965a4f4365aa517fc566bee0e38fe42。

[繁中操作說明](USAGE_ZH_TW.md)，在本 nc18 研究目錄與同一 es912 主機，可用新的專用 state 目錄，不能改動原始實驗或舊 NC17 v1 checkpoint：

    mkdir -p "$HOME/GENESIS_MIND_DEMO_V02_STATE"
    ./originals/genesis_mind ../../i1_evidence_belief/sources "$HOME/GENESIS_MIND_DEMO_V02_STATE"

由 create A、curiosity on、curiosity budget 4 開始，未知詞可提出明確 ID，使用 answer <id> STATUS 等合法回覆。不能將公開人類語言預載或模糊匹配；新語意仍需明確教學。Legacy manual teach while pending 同詞需先 answer/cancel 避免暫留不必要待答，並非本次自主教學驗收的一部分。

## 限制與收件候選

不是自然語言理解、人類盲試、未見語意組合、自然自發目標、長期學習或 subjective consciousness。固定 AI 群組，主實驗沒有已確認經驗故部分真實功能回覆未知，未驗證延後回覆政策、自然語用或一般資料取得。實際回答/拒答權限僅本機受控介面；未驗證惡意 checkpoint 重算SHA、並行多寫者、容量/斷電極限。所有 main、AL-1.4、HOLD、Gemini傳輸限制維持。Root 建議最高限定 NC18_SELF_INITIATED_GROUNDED_LEARNING_ENGINEERING_PASS，沒有策略升級證據。NC19 由既有主審實際明示規劃。

## Three independent raw-only audits

三方各自審查，不重跑或重新評分。01 獨立解碼三份 schema2 checkpoint 完整 header/length/SHA/所有 payload，核對所有26+5+44 pins、真正新教師來源、5個實際 ID 與四次無效回覆；A 重開除了 epoch 與 expired 權限明確變動，其餘私有內容保存；B新建無A知識。02 獨立重建150 demand/327 rows（150決策+150結果+16教師回覆+5初始+5摘要+1外部上界）；16實際請求與回答、總53正確派發=22 accepted+31實際未知、97未掌握需求，無錯誤派發。B1問於需求1/2/3/5、B2於4/7/11/12、B3/B4於1/2/7/12；B1符合外部上界、B3/B4持平，負面效用保留。03 獨立驗證41個原生命令及實際動態 ID、正確回答只建立詞義、重啟前後保存、B拒絕A回覆、已編譯二進位及操作文件。全體稽核一致；B重啟、有B待答時跨ID、v1實際拒絕試驗、未到期回覆延時以及過期後另行合法付費再問（本次已無預算）未實測，不外推。所有原件保留。本固定 cohort 有可觀察策略差異但無足以支撐 reserve 升級的證據；不可稱任意未來順序最佳。
