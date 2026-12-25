# 2026-12-25 · Dot 原生接續裁決（唯讀核查，非新實驗）

## 問題與邊界
發起人允許子研發處自行裁決、無需等上層逐項派工；正式採納、升級及 main 仍由主控。11:07 +08 接通 es912 後核對本機控制工作樹、公開遠端、實際分支與關聯研究；先前離線紙案提出的 supervisor 工作包已被較新研究完成，故撤銷重建該候選的方向。此紀錄只為避免重工、保存本輪各方決策，沒有另開工程或科學實驗。規範基底 [7f8d76e](https://github.com/Yojui-Zhang/GENESIS/blob/7f8d76e14c8fe657de28ad8c68e043d00044808f/docs/DOT_RESEARCH_WORKFLOW.md)；當時公開 main eeea2c0a1103755e7bb2732b8b5300d64aaec6ee，控制與既有研究工作樹不改。

## 實查最新證據與限制
- [C02 77e453a](https://github.com/Yojui-Zhang/GENESIS/blob/77e453ad516618ba34f0ed6188c6aca15e0c13a6/docs/I1_V1_CONTROL_RETURN.md) 與 [SUP01 204f8fe](https://github.com/Yojui-Zhang/GENESIS/blob/204f8fefcee389e94364b48b6735a761264671ca/research/i1_v1_supervisor_candidate/README.md)：已有主管、checked close、原權威及回條候選；4 TU 語法唯一通過，6.69s，未連結／實庫，無需重做。外層資源 [9d1e801](https://github.com/Yojui-Zhang/GENESIS/blob/9d1e801e7dbafec7686f98ff1b52c9814c42624e/research/i1_v1_supervisor_outer_gate/README.md)，[A–C 31a722d](https://github.com/Yojui-Zhang/GENESIS/blob/31a722df12e8cd1f1ffa3de5b9486e28b03be4b8/research/i1_v1_supervisor_ac/README.md) 仍未實際執行；原精確一次性授權不能泛化。
- [VM02 最新 12335a4](https://github.com/Yojui-Zhang/GENESIS/blob/12335a4910aa1aff0b009c81cc4798c8db3e2a0a/research/i1_v1_supervisor_vm_alpine/README.md)：P0 實際 mount/net/IPC/PID 私有子項及 RO/noexec 部分成功；原降權指令因舊 setpriv/libcap-ng 與 kernel cap_38/39/40 不相容退出127；原整體 STOP。宿主前後掛載與保留原件一致，未執行 APK、VM、A–C。不得以更換參數、套件、重試或換機繞過。外部 crash output 歸屬與合計 8 MiB / 90s 仍未核證。
- [原 I1 review index f8068ac](https://github.com/Yojui-Zhang/GENESIS/blob/f8068ac/research/i1_review_index/README.md)、[計畫與規範](https://github.com/Yojui-Zhang/GENESIS/blob/eeea2c0/PROJECT_PLAN.md)；[CSE01 89a56a1](https://github.com/Yojui-Zhang/GENESIS/blob/89a56a1/research/i1_closed_support_exact/README.md) 只證合法整數量尺精確閉界；[GQ01 afea27b](https://github.com/Yojui-Zhang/GENESIS/blob/afea27b/research/i1_goal_query_value/README.md) 目標效益有 off-target tradeoff；[RC01 7233df6](https://github.com/Yojui-Zhang/GENESIS/blob/7233df6/research/i1_residual_censor/README.md) clipping boundary 需真 censor 來源。新來源 423f614、17c8307 未准入，I2 11b7db1/715d397/e52a29c 與 I3 af7c8a3/3baf233 皆已有隔離結果及 HOLD。沒有授權真實新讀數或對照分母足以改變裁決。

## 三個原生 Dot 獨立反審 + Gemini
三方各自唯讀核對實際 Git 及相關研究，不寫入、不執行試驗。指定 GPT-6.2 Astra / Max；本輪沒有額外 Work/Codex 任務。
- 實作：沒有新合法 I1 source-only 題；CSE 接入需真正量尺、RC 需合法 censor 來源、原 timed residual 測件/版本與條件已有覆蓋；避免新 router、重覆試件。
- 科學：下一可否證主張是同當前資訊及成本下，合法較早個體私史能否改善真正具獨立可感後果的行動；同全史卻相反最優行動、強同資訊解析/清空控制追平、或來源/時序/全分母不足皆否決或 UNKNOWN。現條件不足。
- 技術反方：H/T/C、PE、SM/VR/VG/VC/ET、QC/BV/LB/LC、GQ/CSE/RC 均已有實質對照；沒有新的獨立反例足以改變當前准入；禁止再次 P0 或替換工具繞過。
- Gemini AGY 實際 model gemini-4-neon-high，隔離空目錄，僅送公開技術摘要，不取專案原始碼或敏感資料，限定純文字、timeout 90s/print timeout 60s、exit 0，stdout 1,449 B、stderr 0 B。原 [review](gemini_review.txt) SHA256 8948e09e742afd4bc5fc1b630b51fbebccf12139096ec86834b65011ddfc5b53。它一致 STOP；唯一可能額外 static audit 的 link/ABI、合計成本、crash custody 缺口可否決但不能證真運行；此提案因前面已覆核且無可執行驗收路徑，主持 Dot 不採用。模型意見不作獨立執行證據。

## 裁決
**STOP_NEW_SYNTHETIC / HOLD_RUNTIME / RETAIN_ALL_RESULTS。** 不重作監督者、A–C、P0、APK、VM、J2、舊來源/資料、模型訓練或額外靜態矩陣；無新獨立依賴時不為維持算力使用而新增題目。下一真正必要依賴是另經合法決策且實質能證明的隔離場域與出錯輸出歸屬，或合法獨立來源具事前指令／時基／可用界／全嘗試分母。有真資料、可信環境或新准入條件才重開；此回不解除任何 HOLD、不推論正式 I1–I5。若需新特權配置、工具替換或 P0 再試，須另行明示授權及預登，不重用原耗盡批准。

本輪資源：3 Dot 唯讀本機 Git/ref/status、Gemini 一次文字反審，0 編譯／0 DB／0 IPC／0 實驗／0 GPU／0 真資料下載／0 系統設定變更。主控、既有分支及保留失敗皆不改。此支只有裁決文件與去敏模型文字，回退以公開基底 7f8d76e，並不構成新程式基準。遠端驗證方式 `git ls-remote origin refs/heads/dot/i1-resume-audit-20261225 refs/heads/main`。
