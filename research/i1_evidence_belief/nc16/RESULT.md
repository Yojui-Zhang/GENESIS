# NC16｜自主辨識資訊缺口、主動查證與自我修正

Primary es912 Codex v4.1 actual turn 01a2c76a-2331-7ed0-bdf7-e453e6748380；唯一基準 aa54f8ecc734b1627588a48cbff52dbc80562a2c。三項目的：已觀測證據缺口辨識、真實來源讀取及反證、可操作 native CLI。未引入新來源、模型、世界或環境研究。

## 結果（一次凍結實測）

6 個既有真實文件的有限資訊條件 × 5 策略，共 30 個 fresh Actor，70 次初始取得 + 12 次額外真實來源取得；原有來源每次逐位元核對 SHA256。E4/E6 的 availability 為人為關閉選項，並非真實文件故障，未更動原件。Evaluator 147 行、297/297 項檢查通過；獨立 native CLI 13 指令、14 行、23/23 檢查通過，共320/320。各額外讀取先輸出並刷新決策，再以所選 opaque handle 取得驗證來源。無外部腳本指定 auto 來源。

| 方法 | 正確解決 | 合理保留不確定 | 錯誤確定 | 額外查證 | 不必要查證 | 額外取得 bytes |
|---|---:|---:|---:|---:|---:|---:|
| B0 無查證 | 1/6 | 5 | 0 | 0 | 0 | 0 |
| B1 固定順序 | 4/6 | 2 | 0 | 3 | 0 | 97907 |
| B2 最新可用 | 4/6 | 2 | 0 | 3 | 0 | 97907 |
| B3 缺口決策 | 4/6 | 2 | 0 | 3 | 0 | 97907 |
| B4 直接依賴分析 | 4/6 | 2 | 0 | 3 | 0 | 97907 |

B3 對 B0 有實際功能差異；相對合理的 B1/B2/B4 完全持平，沒有額外策略學習空間。本案例所有可得有效額外候選均對應同一缺失版本，所以不能斷言一般主動策略優勢。選擇最簡單可重用的確定性查證，不新增學習模型。

E1/E5 由既見 AL-1.4 明示缺少 AL-1.3 關係，自主選 H02 即 AL13；E6 H02 人為不可用，自主選 H03 即 AL13C；實際補足可觀測正式鏈後支持 I。E2 已支持，ANSWER 不查證；E3 BUDGET_EXHAUSTED，STOP 保持原 conflict/null；E4 UNAVAILABLE，ABSTAIN 保持 conflict/null。保留原 conflict 判斷，MISSING_LINK 為資訊需求診斷而非宣稱所有衝突可消解。

## 操作展示

見 USAGE.md。操作者僅 learn AL12、learn AL14、ask、goal architecture mainline、budget 1、auto。auto_decision 先提交 conflict/null、MISSING_LINK AL-1.3、opaque H02、成本1、原有兩個引用；auto_result 真實 acquire AL13 後變為 supported/I，剩餘0。why 保留前決策，history 實際順序 AL12、AL14、AL13；重複 auto 被拒，STOP 無額外讀取。事先公開選單只有 handle/scope/version/cost/availability，並未透露 AL13 的實際主張或 predecessor；路由映射不供策略，沒有 claim-value/answer table。

## 資源與回退

預登記 97c0fe0df6ecaa470cb8489f17471d6f02f48ab3；凍結 4956676ddf60aacfdb388c9b44bde55c6968f4f9；raw bcda08f12f16236aa05ce9cd58d49f3256d1de08。20 條 freeze、29 條 originals pin；7 stages 及 outer exit0，stderr 空。Eval stdout SHA3d1a6a0cf1b9dc080665a52bd6315d662f8edf04cfad6b52d9d2fd623cea8176（147行169103B），CLI SHAed43757ab3df0e9fabcb3003c35e5401ccad668a920e1ad114761ab2d4e8b3f7（14行23234B）。CPU10.20s wall10.22s peak RSS182596KiB（編譯器）。CPU0/AS256MiB 限制；raw554871B，五份139434B來源共磁碟配置770048B。Evaluator max actor5860B、B3 decision362B、各方法 decision max374B；CLI actor4674B+goal556B=5230B 最大邏輯私有狀態；均低於1KiB decision state 與16KiB總私有，非實際 heap/RSS。

## 限制與收件候選

限定的既有文件正式規範關係，不宣稱一般世界真值、自然語言理解、主動學習模型能力、長期重啟持續性、自主意識或 First Mind 正式完成。沒有真實已核准同權威未解矛盾；多缺口/循環、損毀來源、預算極限未實際驗證。UNKNOWN 缺筆與真實世界因果需另外來源。B1/B2/B4 平手是正確結果；不要擴張版本圖、命名、搜尋或更多相似文件。Root 建議主控最高 NC16_ACTIVE_EVIDENCE_SEEKING_ENGINEERING_PASS；正式裁決與下一項由既有 Codex 決定，NC17 未放行。未傳外部 Gemini，main 與所有 HOLD 維持不變。

## Independent raw-only review

三名 Dot 各自查核，未重跑 evaluator/CLI 或 grader。01 核對20+29 hashes、5份 Git exact originals、82 evaluator 及3 CLI真實取得、12 次提交先於額外取得，9筆後續 CLI引用均已取得。02 獨立重建30組結果與 B0–B4 資料可用性、取得及成本；17 resolved/13 warranted uncertainty、0 false certainty/other；每策略初始416641B，B1–4額外97907B，全部 evaluator 累計讀取2474833B，非磁碟配置。CLI另92940B。03 核對14行原始互動、先承諾後實際讀取、來源原文及完整 why/history、只允許一次 auto，以及實際私有峰5230B。三方一致無阻礙工程收件；決策輸出程式順序是靜態與實際行序證據而非 syscall instrumentation。不得將有限選單的持平結果擴張為泛化的自主性。所有原件已保存。
