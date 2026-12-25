# GENESIS 主控交接

**[並行研發](#dot) · Dot 03 待通知接班，環境由主控處理。** 先讀 [AGENTS](AGENTS.md)、[當期主線](PROJECT_PLAN.md)、[分支、實驗與資料索引](docs/BRANCH_MAP.md) · [主控收件](RESEARCH_HISTORY.md#i1-evidence)。[AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md) 不變。前一班的派工與分支建立步驟已失效。

**恢復點**　舊輪交班 a72a268，Dot [287037b](https://github.com/Yojui-Zhang/GENESIS/tree/287037baa0a84a286c5c09a779128df4da5e5ab9) 留作工程證據與相容研究基準。不要在已交回分支續寫。正式 I1 未通過，[P0 隔離驗證](https://github.com/Yojui-Zhang/GENESIS/blob/d9e6f14/docs/I1_PROJECTION.md) 已收件，[P1](docs/I1_AUTHORITY.md) 已有兩項設計反方意見，隔離分支 console/i1-intent-wire 的 e560207 僅驗終止式回合。隔離分支 console/i1-live-round 的 3120237 已驗有限[活程序通訊](https://github.com/Yojui-Zhang/GENESIS/blob/3120237/docs/I1_LIVE_ROUND.md)。已查舊請求，請求層已限定收件，不重跑 P0，不執行 J2。舊 Dot 分支 87a959d 及原 HOLD 均保留。

- [R16 原派工](docs/R16/DISPATCH.md)已收件，N、Q、I 保留各自封版，不重新領件。R17-P、R18-G2-P 已有限結案。R18-D 在正式執行之前停止，P01 未建立，A/C 均無結果。收據不代表全機狀態。
- 僅就 R18-D，在發起人明示恢復後審查新增證據。必須符合 [P01 原限制](https://github.com/Yojui-Zhang/GENESIS/blob/21a760782c1b0b8bc2d2797f73efc08a96251856/docs/R18/deployment/P01.md)，禁止以重開預檢、改名、換機或自動重試繞過。恢復審查與准許執行是兩次不同裁決。
- [A3](docs/A3_SOURCE_REVIEW.md) 缺跨環境持續關係、失效反例及獨立來源，維持 HOLD。原 A4、P1F、B42、正式 G5 升級及大型訓練未放行。[歷史實驗](RESEARCH_HISTORY.md)與[前一版交接](https://github.com/Yojui-Zhang/GENESIS/blob/d6e7b59e67e9f8a1984792f391bbfd8f99fddef1/HANDOFF.md)只供追溯。
- main 只同步可公開的提交。dot/r16-control-20261223 與 dot/r18-g2-d-20261223 保留為停止點，分支原件用提交 SHA 追溯。dot/continuous-research-20261223 含本機限定歷史，不得整支推送。

## 接手與分工

只需讀[排程與架構表](PROJECT_PLAN.md)、本頁及該題的[來源判斷](docs/SOURCES.md)。發現分支進度與排程不同，先比對 base、提交與證據，不能從分支名推定已採用。

```text
G1 意圖與功能 → G2 部件與幾何 → G3 物質與外觀
                                      ↓
私有感知 → G5 記憶、情緒與行動提案 → G4 物理候選
   ↑                                  ↓
已提交快照 ← GSC 驗證後唯一提交，拒絕則保留原狀
   └→ Studio / Cinema 純觀測只讀
```

這是責任圖，完成度以各項證據為準。世界學習可讀觀測及來源，個體信念、研究假設均不可直寫事實。C++ 正式運行，Python 離線訓練評測，共享計算或權重仍受 AL-1.4 約束。

<a id="dot"></a>

## Dot 03 · 早期私人經驗是否有額外預測價值

接班通知後，先讀 origin/main 最新分工和本頁。起點為 909a462 加本次交接文件。先核對實際 SHA 和工作樹。已有同支時沿用其乾淨工作樹，若已有後續提交，先讀交回紀錄，不重設、不重領。以下只供首次建立，目錄可換成未占用的可寫路徑。不可從私有控制支派生或推送其歷史。

```bash
git fetch origin
git worktree list
git merge-base --is-ancestor 909a462 origin/dot/i1-evidence-03 &&
git worktree add -b dot/i1-evidence-03 ../GENESIS-Dot03 origin/dot/i1-evidence-03
```

[上輪研究整併](docs/BRANCH_MAP.md#dot02) · [來源取捨](docs/SOURCES.md) · [P1 權限](docs/I1_AUTHORITY.md)。[57d138b](https://github.com/Yojui-Zhang/GENESIS/tree/57d138b/research/i1_memory_read) 的 seek 不讀文字。[cc10c86](https://github.com/Yojui-Zhang/GENESIS/tree/cc10c86/research/i1_binding_read) 只證合成讀取，已知八維規則的最近鄰滿分。兩者都不能提供真實早期觀測。

### 工作順序與自主續研

1. **03A 來源判別。** 優先非敏感、具完整運行紀錄的機械系統。最多三個實質不同的新候選或有新證據的舊來源。每個只追一條能改變裁決的原始證據。核對版本、使用權、個體和批次、早期讀數取得與可用時間、決策切點、計畫與實際動作、獨立後果及失敗分母。有合格實例即轉 B。缺授權、時序或分母先列未知，換來源。全阻塞轉 D。
2. **03B 可辨識性。** 只用已授權資料。先固定單位、誤差、時間容差、成本與分組，按獨立運行根切分，禁止重疊視窗跨組。找同當前可見量、不同本人早期資訊的實例，配對不能看後果。報完整分母及排除原因。一對只證可行。同史不同結果先查隱變量及隨機性。時序交疊、後果是命令回寫或缺獨立切分則轉 D。
3. **03C 最小離線比較。** B 通過且有獨立未用測試根，才凍結切分、主指標、最小有效差、缺測界與退出條件。固定當前查詢、情緒、目標、舊控制量與決策時鐘，對比同策略清空、同資訊強解析法及本人歷史。逐根報差值、拒答、錯配、位元組與運算成本。沒有自然對應的模型輸入，就只報解析對照，禁止補造四筆或強轉 16 維。缺測界跨門檻留未知，未勝基準保留負例。即使勝出也僅限預測，不能推定未選行動收益。
4. **03D 離線替代交付。** 針對最有希望但受阻的來源，提出可否證的最小採集設計。對照[現有單次派送](https://github.com/Yojui-Zhang/GENESIS/blob/6a5c93b/docs/I1_PRIVATE_OBSERVATION_RETURN.md)，指出哪一筆新增量測或時間界能區分「歷史有用」與「當前資訊已足夠」。用一對相反預測列明來源、時序、失敗分母、獨立結果、成本及必要權限。單一改動不足則給反例與最小缺件。僅交設計，不啟動採集、世界作用或新模擬器。

可提前分段回報並自行開 dot/i1-evidence-03-* 反證，例如檢查合法時鐘界限變化或排除批次身分捷徑後，原增益是否消失。先記會改變哪個裁決，無需等候逐件審查。三組實質不同對照無收益停該假設。已有同結論就引用原件，無新決策價值即收束，不重做合成矩陣、工具或報告。

### 執行與阻塞處理

- 每組先預登，首批預設單 CPU、90 秒、暫存與輸出合計 8 MiB，更嚴原規約優先。限查公開元資料與已授權離線分析，不能縮掉反例或缺測分母以符合預算。超限則轉 D 報估算。
- 用現有直譯器絕對路徑，確認匯入來自新工作樹、可用核心及新的產物目錄。缺套件或權重先核路徑及摘要，不修共享環境、不重訓。網路受限先查已核證快取，保留失敗轉離線。一次性取得失敗不重試。外部反審不可用記 NO-REVIEW，不自行補簽。
- 主控並行負責環境與正式裁決。Dot 只寫自有工作樹與產物，不改 main 或門檻，不開庫、不跑 IPC、J2、VM、GPU、第二機，不下載未授權原始資料。先前單次授權不沿用。
- 研究支以 research/i1_evidence_03/README.md 一份索引交回起點、各支 SHA、凍結、來源取捨及重查條件、命令、摘要、資源、完整分母、失敗與未知、回退及最小下一步。不推私人資料或權重。核對遠端，推送失敗保留本地 SHA，先 fetch 查分歧，必要時推新支，不強推。只有主控可合併、採納及放行。

**主控 · 環境與執行。** [ENV-AC02 交接](https://github.com/Yojui-Zhang/GENESIS/blob/6b3f412/research/i1_native_env_reassessment/CENTRAL_HANDOFF_20261225.md) 已收。共享機不改 Apport、日誌、權限、CUDA 或套件，不重跑兩次 VM 停止點。只有新增可核證的隔離與所有可歸屬輸出硬界才重新評估。優先利用現成專用環境，換機或換執行方式另審授權，不能移用舊許可。不得靠事後清理或放寬成本口徑通過。

[原 A–C](https://github.com/Yojui-Zhang/GENESIS/blob/31a722d/research/i1_v1_supervisor_ac/README.md) 只適用 f470d18 原樹及指定環境。每階段單核、編譯與執行合計至多 90 秒、總輸出 8 MiB，包含 helper、錯誤、開啟但已刪檔案及宿主輸出。實占及表觀分開核算。未證全部先決條件前不建庫、不連結、不試跑。合格後仍須 A 收據通過才 B，B 通過才 C，未知即停。D–F、IPC、J2 及舊世界不放行。即使通過，也只證管理交易，不證私史學習。依 PROJECT_PLAN 的 P1 行動門檻另審。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
