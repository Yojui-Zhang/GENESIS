# GENESIS 主控交接

**[Dot 02 已備妥](#dot)，待發起人通知接班。** 先讀 [AGENTS](AGENTS.md)、[當期主線](PROJECT_PLAN.md)、[分支、實驗與資料索引](docs/BRANCH_MAP.md) · [主控收件](RESEARCH_HISTORY.md#i1-evidence)。[AL-1.4](docs/ARCHITECTURE_LOCK.md) 與 [MAB-1.1](docs/REQUIREMENTS.md) 不變。前一班的派工與分支建立步驟已失效。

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

## Dot 02 · P1 管理入口與自主續研

[Dot 857cfda](https://github.com/Yojui-Zhang/GENESIS/blob/857cfdad89a0faa0a67cbf05e31c64ad39ad94db/docs/I1_V1_ADMISSION_RETURN.md) 已交回，原[派工與自主續研規則](https://github.com/Yojui-Zhang/GENESIS/blob/adba7a6/HANDOFF.md#dot)僅供追溯。原支不續寫、不整併。[主控 56c3b91](https://github.com/Yojui-Zhang/GENESIS/blob/56c3b91898b2c0397cc16a8de9886369d7366088/docs/I1_V1_OWNER.md) 以 712e458 為底，限隔離編譯。參閱 [准入裁決](docs/I1_AUTHORITY.md#p1-v1-准入裁決)。

**接班**　發起人通知後由 Dot 單獨工作。用乾淨工作樹取 origin/dot/i1-v1-control-02，記下起始完整 SHA，確認 56c3b91 為祖先且起始程式與它相同。分支已同步主線交接文件，不從 main 重建或混入本機歷史。先讀分支 docs/I1_V1_OWNER.md 的編譯方式與上述裁決。此輪 C、R 指推進時間、撤銷感測權，與 I1 的成本及反思里程碑分開。

### 首要交付，按依賴推進

1. **縮小可呼叫範圍。** 在隔離分支 native/world/axial_contact.hpp 與 tests/i1_v1_owner_compile.cpp 實作最小受信管理端。列出可信新根、目錄控制、實例綁定及生命週期前提。Fresh 私有持有原 World 和原連線，只容許管理 C/R，不公開任意 submit、路徑、裸連線、World、轉接器或第二入口。重用原交易與列驗證，禁止重開、活庫 fileSHA、改 schema、改 solver 或分叉寫入邏輯。缺少可信來源則封閉，寫出最小缺口，不編造權限。
2. **驗證讀權與結果。** 區分管理查詢權和可撤銷的感測權。只在同一可信讀取範圍核對實例、原鍵、原始型別與位元組、摘要和鏈。列明 BEGIN、追加、COMMIT、清理失敗與回覆遺失時可觀測的證據。提交結果不明不得回報未提交、成功或自動補做。清理失敗須封閉。若現有介面無法區別，保留未知並指明需要哪種回條。
3. **給主控可決策的結果。** 編譯正控須能表達受限 C/R，負控須拒絕暴露所有權、複製交易、任意作用與越權讀取的入口。原 CLI、supervisor 同步語法檢查。執行期性質另列未驗。逐項判定舊 A–C 是否具備申請條件、最小反例及欠缺證據。D/E 需真故障回條，F 需真忙鎖另審。六項皆不執行。若無法滿足唯一權威，停止該候選，保留差異與回退點。

### 提早完成可自主接續

依序選仍會改變准入判斷的問題。可自行預登、實作、驗證、修正和提交，不需逐項等待。前題受阻可轉不依賴它的題目。新方向從本班已提交節點另開 dot/i1-v1-control-02-*，記錄依賴，不混入首件。

- 優先找同一候選中會誤認結果或洩漏權限的具體反例。可做最小純函式離線測試，對照修正前後，禁止另造模擬資料庫或重做既有抽象矩陣。
- 若入口已收斂，可獨立研究 Probe 與 IntentWire 同一活會話重建 wrapper 的已知缺口。限隔離型別設計及編譯負控，要求同一持有者不能重建或回走舊派送。不可接上 C/R、啟動會話或宣稱防重播已通過。
- 可自提其他直接影響 P1 單次授權或私有觀測完整性的反例。先寫「哪項裁決會因結果改變」、基準與可否證條件。無新決策價值即收束，不擴通用框架、工具、文獻庫或報表。三組實質不同對照無收益，停該假設。

**操作邊界**　每組預登對照、失敗條件及回退 SHA，單 CPU、每組至多 90 秒、暫存 8 MiB，獨立目錄。候選僅 C++17 -fsyntax-only，不連結執行。只可執行完全不依賴資料庫與通訊的純邏輯測件。禁開任何 SQLite（含記憶體）、整套會開庫的測試、writer、IPC、施力、J1/J2、重跑 P0、正式資料與權重。不得自簽放行、更改門檻或合併 main。原 HOLD 持續。

**交回**　僅推本班公開研究分支並核對遠端。在主工作支用一份 docs/I1_V1_CONTROL_RETURN.md 累積預登與交回。列分支、基準、凍結提交、變更、指令、正負控、退出碼、成本、失敗與未知、回退及最小下一步。區分靜態推論、語法通過、純測件和真運行。通知主控各支最終 SHA，由主控取捨及決定是否另行放行。沒有新的合法問題時交回，不以增加測件數充當進度。

封存問題為 R18-D 能否安全取得同量尺粗面 A/C。細面差 7.29356% 已超過 5%，粗面未知。F02 只驗隔離正控，第二主機不自動取得 P01 資格。若無新增合格證據，維持停止，不產生另一輪同內容預檢或報告。
