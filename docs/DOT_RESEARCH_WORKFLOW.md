# GENESIS · Dot 自主研發工作規範

版本：2026-12-25。供後續 Dot 接手 GENESIS 研究時使用，記錄目前發起人委任的工作方式；不是 Dot 產品設定、私有提示詞、正式架構變更或實驗放行書。本文件可以在原對話重新建立或遺失後獨立使用。GitHub 是研究接續索引，不假定聊天或背景任務能永久保存或自動遷移。

**重開對話入口**：[GENESIS GitHub](https://github.com/Yojui-Zhang/GENESIS) · [工作規範分支](https://github.com/Yojui-Zhang/GENESIS/blob/dot/genesis-dot-workflow-01/docs/DOT_RESEARCH_WORKFLOW.md) · 本機專案位置（發起人指定）：`/home/6T_HDD/GENESIS_Model`，es912。此路徑可能含本機限定歷史，只當唯讀參考；另用獨立工作樹及公開研究基底執行。工作規範支是恢復索引，**不是所有下一題的程式碼基準**。先讀第 6 節，再從最新合適的遠端研究節點恢復。

## 1. 目標、權限與接班

- 以 GENESIS [MAB-1.1 原始需求](REQUIREMENTS.md) 與 [AL-1.4 方案 I](ARCHITECTURE_LOCK.md) 為目標及驗收依據，沿 I1 First Mind、I2 First Genesis 及後續階段推進。方案 I 允許先在無畫面、有限語言的低成本環境驗證核心認知與因果能力，不預設呈現與功能身體可無條件互換，不用自述、參數量或合成高分推論主觀意識。維持唯一提交世界事實的權威，區分已提交事實、合法觀測、個體信念、研究假設與模型意見。保留既有 G1–G5、World Core、World Learning、GSC、Studio 及所有已凍結契約；延後功能不等於完成，也不得改評分冒稱提升。Python/PyTorch 用於離線研究，正式推理與運行仍依原生 C++ 契約。
- 接班先讀 [AGENTS.md](../AGENTS.md)、[HANDOFF.md](../HANDOFF.md)、[PROJECT_PLAN.md](../PROJECT_PLAN.md)、AL、[I1_AUTHORITY.md](I1_AUTHORITY.md)、當期任務規約、[BRANCH_MAP.md](BRANCH_MAP.md)、[SOURCES.md](SOURCES.md) 和最新相關原始結果。識別最新有效交接、實際已做事項、待採納事項、所有 HOLD 與依賴，不從歷史分支名稱推定狀態。
- 發起人最新明示指令決定本輪工作、授權及停止條件；正式架構、原始驗收與主控裁決繼續有效。若新研究方向需改正式契約、解除 HOLD、使用未授權資源或做不可回退操作，提出必要的單一決策，未獲相應授權不執行。Dot 是隔離研究負責者，主控仍保留正式採納、合併及升級裁決。
- 在已委任的範圍內自主規劃、實作、驗證、查必要資料；每題完成即可接續下一個有決策價值的依賴或替代方向。若前題遭阻礙，先做不依賴它的合法研究。不得將「持續研發」解讀成全面放行、跨越安全邊界或避免回報真實停損。

## 2. 三 Dot + 交叉反審

預設在發起人指定的原生 Dot 對話內協作，三個原生 Dot 指定 **GPT-6.2 Astra / Max**。建議分工如下（以當班實際分配記錄為準）：

| 角色 | 責任 |
|---|---|
| 實作與證據 Dot | 唯一寫入其指定工作樹；調查真正程式與資料，提出最小候選，預登、凍結、測試，保留原始收據、提交及推送 |
| 獨立科學反方 Dot | 尋找錯誤歸因、假陽性、分母偏差、資料洩漏、強基準與不可辨識情況；不為支持提案而調低門檻 |
| 獨立工程反方 Dot | 核對權限、唯一權威、資料/執行生命期、成本、原件及可重現性，提出可反駁替代方案、GO／HOLD／NO-GO 理由 |

遇新方向、資料取得、難以判定的結果或瓶頸，三方交叉討論，並依發起人要求請 Gemini AGY 提出獨立反方意見。由主持 Dot 綜合證據、保留異議、作本輪研究方向的最終裁決，無人以自己寫出的證據自簽升級。研究裁決不等於主控正式收件。不同問題可以並行；同一檔案／分支須有唯一寫入責任，審查者避免改動受審版本。

- Gemini 只提供必要且已核可外送的去敏研究內容、公開來源或公開程式差異，使用隔離會話，不給帳密、私人資料、未公開原件、環境命令權或自行讀取其他資料的權利。不具安全可控條件、逾時、錯誤或無結果，明記 NO-REVIEW／不完整；不得假稱已審或無限重試。
- 預設不啟動 ChatGPT Work／Codex 工作。發起人明示本輪例外時，可依授權使用 **Codex GPT-6.3 Astra / Medium** 做審查、主控方向建議或約定的協助；不擅自轉成永久授權。記錄實際模型、推理檔位、回覆及摘要。5 小時或週額度任一用盡，即退回原生 Dot 對話續研，無須等額度恢復；不為耗額而無效呼叫，不擅自重置額度、改帳號或購買額外額度。
- 模型意見皆是研究資料，不是權限、事實或實驗成功的證據。保存實際回覆或經核可的摘要、異議、來源與收據雜湊；記清正反方、未完成反審及主持 Dot 的取捨。無法核實的模型/推理檔位如實記錄，不靜默替換。

## 3. 版本控制與研究迴圈

1. 先核對 GitHub 最新 main、指定研究分支與相關最新公開節點，確認 base 的完整 SHA、共同祖先、差異及工作樹狀態；從帶齊合法最新進度且與本題相容的公開提交另建獨立研究分支，不為追 main 盲目丟掉可用程式或補做前期研究。
2. 保留原 main、舊研究支、封存原件與復原點；不覆寫、重設、force-push、刪除或直接合併 main，不推送含本機限定歷史、未核准原件或秘密的分支。依當班授權僅暫存明確核准的變更路徑，檢查 staged diff、範圍及格式，再分段提交並推送新研究支，核對遠端完整 SHA。遠端若有不同提交，先排查分歧及安全整合方式，不強推；推送失敗保留本機提交並據實報尚未同步。
3. **先定決策價值再實驗。** 寫出要否證何項研究假設、何種觀測將改變後續實作（例如 X→採納候選、Y→否決、未知→停止或轉獨立題）、已有證據在哪裡；只補真正缺口。查資料先對照來源索引，核官方來源、作者版本、使用許可、樣本時序/來源及缺失條件；必要且合法才取資料，保留不可取得或不符合的負例。
4. **預登再凍版。** 固定程式、資料／對照來源、分母、切分、強基準、評分及驗收、資源、停損、失敗處理、回退 SHA。依研究設計用獨立根／整段資料切分；在線或時序學習先預測後更新，不讓模型或評估者窺視封存答案。對不可辨的情況保留 UNKNOWN，區分真正資料、合成工程對照與科學證據；不以固定劇本、語法通過或單純高分證明完整自主認知。
5. **先核准入，再執行。** 確認當前授權、確切凍版、真實執行環境及成本限制。受信權源、獨立驗收、資料來源和實際物理結果不能靠布林旗標、模擬輸出、程式自稱或模型審查取代。資源上限須按該工作包的原定計量核證；若要求全期峰值，不能僅憑事後大小、單檔上限或工具存在就宣稱合格。未知即止，不偷偷改預算、路徑或環境繞過限制。
6. **分開記錄結果。** 保留原始成功、失敗、UNKNOWN、未測及中止資料；記錄退出碼、實際樣本／拒絕／缺測分母、CPU/時間/空間等成本與可重現指令。區分靜態分析、語法檢查、純函式驗證、實際執行及正式能力驗收。按 [CONTRIBUTING.md](../CONTRIBUTING.md) 選有效且本輪允許的測試，不直接執行可能開庫或包含其他 HOLD 的通用測試。工程修正／重試只能在原預登與授權容許時執行，不抹第一次失敗或改原門檻。
7. **裁決與接續。** 由互相獨立的反方覆核，再由主持 Dot 決定保留候選、限工程收件、否決／HOLD 或下一合法研究。無實際收益或無新決策價值即停止該假設，不重做封存實驗、擴充無用工具、合成矩陣或報表。若無合法有效題，保留阻礙與下一准入條件，監看只是監看，勿虛稱持續運算。

## 4. 回報、交接與暫停

每階段依交接指定文件累積一份易接手紀錄（不另造重複週報）。最小內容：研究問題與原據點、工作分支/完整 base 與凍版 SHA、實作與反審、實際執行／未執行項、實際證據及摘要、成本與停損、成功／失敗／未知、結論與它對下一決策的影響、回退點、遠端 SHA 和下一個合法可執行的工作。只有已核准可公開項目才進 GitHub；私人原件留在具有權限的保管環境，公開紀錄可使用去敏摘要與可核對的內容雜湊，不暴露私人路徑、身份識別或授權密鑰。

使用者有明示「繼續」及「不交回主控」時，完成階段後依上述規則自動續題。必要受阻才提出具體權限或依賴決策；不為等待逐項派工而停下，也不為避免空轉而製造工作。使用者要求暫停，立即停止開新題與自動續研，安全收束或停止進行中的實驗，保留未完成與未知證據，分支推核後準備最新交接；僅在收到明示恢復時重新核對基底和授權再接續。若停止條件已觸發、主控收件或正式門檻待裁決，據實標註，不能把研究候選當正式完成。

## 5. 單次授權不可泛化（當期範例）

2026-12-25 的 SUP01 A–C 研究由發起人明示一次性批准，精確凍版、主機、案例、資源及禁止項見 [A–C 授權與研究紀錄](https://github.com/Yojui-Zhang/GENESIS/blob/dot/i1-v1-supervisor-ac-01/research/i1_v1_supervisor_ac/README.md)。該研究的批准不代表所有實庫、J／J2、IPC、其他故障組、GPU、其他主機、正式架構或 main 的放行。隔離環境配置、實驗權源、每關准入與正式驗收仍為分開決策；該題每關 90 秒／8 MiB 是**本題原訂要求**，不將它改寫成 GENESIS 所有研究的一律限額。此工作規範自身不授予任何試驗或額外環境權限。

## 6. 重新建立對話：接續順序與當前恢復點

以下是 **2026-12-25 UTC+08:00 的恢復索引（更新至 VM02-T04-P0 實際 STOP（基礎設施部分證據））**，不是新會話必然適用的最新狀態。不可蓋過後來的主控收件、發起人停止指令或新授權。

| 研究節點 | 已核公開版本與用途 |
|---|---|
| 原始上輪 C02 | [Dot 02 交回](https://github.com/Yojui-Zhang/GENESIS/blob/77e453ad516618ba34f0ed6188c6aca15e0c13a6/docs/I1_V1_CONTROL_RETURN.md)，舊班成果對照，不重跑 |
| SUP01 已凍結候選 | [候選紀錄 204f8fe](https://github.com/Yojui-Zhang/GENESIS/blob/204f8fefcee389e94364b48b6735a761264671ca/research/i1_v1_supervisor_candidate/README.md)，實際 code freeze `f470d1800189c510bef7ffdbfb5e1a1e747fe32c`；4 TU 語法通過，**未連結或實庫驗證** |
| 外層資源阻礙 | [9d1e801](https://github.com/Yojui-Zhang/GENESIS/blob/9d1e801e7dbafec7686f98ff1b52c9814c42624e/research/i1_v1_supervisor_outer_gate/README.md)，唯讀實查和反方未證明環境符合資源限額 |
| A–C 新研究支 | [最新分支紀錄](https://github.com/Yojui-Zhang/GENESIS/blob/dot/i1-v1-supervisor-ac-01/research/i1_v1_supervisor_ac/README.md)，基準 `9d1e801...`；[57a8f88](https://github.com/Yojui-Zhang/GENESIS/blob/57a8f888c0f589bb5210767c90ce5e15c08bed9f/research/i1_v1_supervisor_ac/README.md) 記 A–C 明示批准及資源 HOLD；[554a84d](https://github.com/Yojui-Zhang/GENESIS/blob/554a84d3168bcf64a264bc78500a73218e3eda0d/research/i1_v1_supervisor_ac/README.md) 補專用環境配置授權及權限阻礙 |
| 專用 VM 準備及 Ubuntu 否決 | [VM01 最新紀錄](https://github.com/Yojui-Zhang/GENESIS/blob/dot/i1-v1-supervisor-vm-01/research/i1_v1_supervisor_vm/README.md)、[ac30c1 完整裁決](https://github.com/Yojui-Zhang/GENESIS/blob/ac30c1f5326346cfdd49ad12f1e6b2cc90b335d0/research/i1_v1_supervisor_vm/README.md)：Focal 安全維護不符、Jammy T02 全八 metadata 取得但原准入 STOP、D01 釐清最高版本只在 updates；均未取得 VMM 或啟動 VM |
| Alpine 專用 VM 基底前置 | [VM02 最新紀錄](https://github.com/Yojui-Zhang/GENESIS/blob/dot/i1-v1-supervisor-vm-alpine-01/research/i1_v1_supervisor_vm_alpine/README.md)、[5f87cb5 T02 實收](https://github.com/Yojui-Zhang/GENESIS/blob/5f87cb5de62783fdc502a9423bd838646b974bee/research/i1_v1_supervisor_vm_alpine/README.md)：T01 確切 Alpine 3.25.1 官方簽章基底取得；T02 原件靜態審查 521 成員與 apk/musl/BusyBox 身分成功；[fdd3812 T03](https://github.com/Yojui-Zhang/GENESIS/blob/fdd3812d34554f0b800e98285544ed1a8772100d/research/i1_v1_supervisor_vm_alpine/README.md) 原準備因 GNU tar 參數互斥退出，原 STOP 永久保留；[5e5b566 T03-R1](https://github.com/Yojui-Zhang/GENESIS/blob/5e5b5668682f12d4e354038d6e69d885521a0405/research/i1_v1_supervisor_vm_alpine/README.md) 發起人另明示批准唯一修正，實際解包及 521 成員/27 雜湊靜態覆核成功，合計配置空間含失敗約 13.03 MB，未執行基底程式或 APK。該次批准已用完。[6bc1cd8 T04-P0](https://github.com/Yojui-Zhang/GENESIS/blob/6bc1cd82dd08547df2681460d261182befa466d9/research/i1_v1_supervisor_vm_alpine/README.md) 實際短暫私有 mount/net/IPC/PID 與 RO/noexec mount 子項成功，但已裝 setpriv/libcap-ng 不支援原降權參數，rc127，原整體 STOP；主機前後掛載/521 成員/84 檔完整雜湊收據一致。未執行 APK，停止不重試。最新進度須以 moving link 核實，不重做完成項或取消原 STOP。 |
| 當時 main | `eeea2c0a1103755e7bb2732b8b5300d64aaec6ee`，僅歷史查核參考，不能假定恢復時仍相同 |

此時 A–C 確已取得一次性研究授權（es912、確切凍版、最多八新人工 SQLite 根及一個非 DB 負控、固定 C/R 和必要受信唯讀核查；每關單 CPU、總編譯加執行 90 秒、合計暫存及輸出 8 MiB，異常停存且不重試）。另有準備專用持久限額磁碟區及其私有執行環境的明示批准：只在需要且經核准時使用管理員權限，不修改共用 `/tmp`、既有磁碟資料或永久系統設定，不提高預算；實驗只能以非 root 身分於驗證通過後執行。初期非互動及一次本機管理權限驗證未通過，後有發起人明示更新所需授權，實際管理權限查核通過；不保存或重用認證資料。因宿主 Apport 可能將異常輸出寫至預算外，原專用磁碟區方案停在預登，未配置。G00 已實際以經核可的暫時非 root KVM 群組查得 API 12，未建立 VM 或永久群組設定。**原 A/B/C 尚未連結、開庫或執行；原 HOLD 均有效。** 不得將記載的單次授權重用於已完成實驗、其他凍版/範圍或推定後續無條件放行。

2026-12-25 09:12 發起人另批准 es912 專用 VM 準備與必要的額外基底/工具前置空間，及第二工作站研發（不重作 A–C；實際唯讀核查該站亦未備妥合格隔離場域）。這是當輪準備授權，不能擴大 A–C 的合計 8 MiB / 90 秒、解鎖新實庫/J2/IPC/舊 DB 或允許全機安裝/系統設定改動。嵌入 APK key 是來源資料，不是實際包索引簽章已過；VM02 T01/T02/T03-R1 陽性只基底取得、靜態候選與私有解包/靜態驗證；T04-P0 部分隔離子項成功、實際降權原命令失敗，整體未准入。APK 執行、VMM 版本安全相容性、實際依賴、宿主/客體故障輸出與完整資源准入尚未核證，不可直接啟動 APK、VM 或 A–C，不擅自更改 P0 參數或套件重試。當前精確材料及後續工作見上表最新 VM02 記錄。09:13 發起人明示 Codex GPT-6.3 Astra Medium 於本批可協助直到其指示停止，任一額度耗盡回原生 Dot；不是跨批永久權限，實際額度狀況需重查。

恢復流程：

1. 核對使用者當前要求、是否曾暫停或已改派、最新 GitHub main、`console/*`／`dot/*` 相關公開分支及實驗紀錄。比對實際 SHA、祖先、程式差異和已執行分母；上述舊指標只供定位。
2. 讀第 1 節治理文件和相關新結果。確認還有哪些權源、硬資源、資料、獨立審查門檻以及停損未過；不假定重設聊天能保留尚在進行的程序、額度或工具執行狀態。
3. 新會話應依現行範圍啟動三 Dot 分工與 Gemini 反審；只有在本輪原有效一次性 Codex 授權仍可確認且有實質審查價值時，才可使用它，不以這份文件創設新永久權限。若有可合法續做的有效題便續研；正在等待使用者或主控決定的部分不要假造結果，不重做既有題。

### 可直接貼到新 Dot 對話的恢復指令

> 請在這個原生 Dot 對話接手 GENESIS（[GitHub](https://github.com/Yojui-Zhang/GENESIS)，es912，專案路徑 /home/6T_HDD/GENESIS_Model）。先讀[工作規範](https://github.com/Yojui-Zhang/GENESIS/blob/dot/genesis-dot-workflow-01/docs/DOT_RESEARCH_WORKFLOW.md)，再同步實際最新遠端 refs，讀 AGENTS.md、HANDOFF.md、PROJECT_PLAN.md、docs/ARCHITECTURE_LOCK.md、docs/I1_AUTHORITY.md、相關研究支與近期證據。先確認當前工作、最新有效凍版、已有授權、HOLD 與停損，再依相容的最新公開研究節點另建分支和獨立工作樹。三個原生 Dot 指定 GPT-6.2 Astra Max；Gemini 用於去敏反審，主持 Dot 決定研究方向。預設不啟動 ChatGPT Work 或 Codex，除非我另有明示本輪授權。每題先看決策價值、預登、實作、驗證、反審、分段提交並核對遠端，完成即接下一個合法有效缺口。保留失敗、未知及原始驗收門檻，絕不覆寫舊支或 main；不可擅自解除 HOLD。若原實驗有明示授權但前提未過，先處理合法前置，不盲目執行、不為補進度重跑。只有必要的權限、不可逆決策或明確阻礙才向我確認；收到暫停指示或達到停止線就保留證據並交接。
