# XMT01 close · INVALID_INCOMPLETE

**一次實際執行，未完成研究矩陣。** 唯一封版 `14e8e22410f91cee8d48c474b1eb009ae618c951`；事前預登 `12a3ffd9e917e706d8b215457ca35922557e44dd`；[研究設計](README.md)、[封版](FREEZE.md)、[原件摘要](RECEIPT_METADATA.json)。保留失敗封版與六份原件；本提交僅彙整回條，無原始封包、完整狀態或任何額外執行。

## 實際證據
- 外層 exit 1，0.49 s，峰值 RSS 47744 KiB；子程序已回收；無 timeout/pipe overflow。六固定輸出及資源檢查均符合；總 apparent 10130 B、allocated 20480 B。非 host quota 證明。
- 原預計 48 真物理步、16 mounts。實際僅第一組 shared actor 的第一次根碰撞：committed/entered/returned/valid/delivered 各 1。完整 trace 501 B 五筆（b1、e2、c1、r1、d0、s0），無未結 c。0 完成 arms/rows；0 hinge steps、0 遷移決策、0 hidden edit。不計未執行案例為通過或失敗。
- 碰撞實際執行並合法送達；兩獨立 Dot 與主控各自只讀稽核回條，真物理根狀態獨立解析最大絕對差 1/5066549580791808，低於預登 1e−10；hinge rest 精確，原意圖與回傳 Keyframe、rig digest 一致，實際感測量化獨立重建一致，依法形成的先驗區間包含本案例真值。這不構成跨機制轉移或控制效益。
- MOUNT、COMMAND1、RECEIPT1 三個 W19 packet 已實際成功消費。DOMAIN 為第四個 packet，寫入事件紀錄後即失敗，未完成 actor consume、未進入獨立 replay 或後續作用；不可把已記錄事件當成送達。沒有關節新觀測、預測或完整負控。

## 失敗裁決及後續
原件 result 為 `INVALID_INCOMPLETE`，stage actual_step，AssertionError（無額外訊息）。靜態回溯 [policy.py:120](policy.py#L120)：DOMAIN 條件比較七項左元組和六項右元組，永遠不相等。此為三方封版審查均未捕捉的協定實作缺陷，非資源問題或研究假設的負結果；原事件順序及斷言足以重建確定失敗點。保留原始失敗，不修改既有 freeze，不重跑、不補算結果。未來候選在研究封版前宜增加針對固定封包狀態機的靜態欄位 arity 檢核；無需新增架構或更動正式契約。任何重驗均須另行授權、另案預登；不由本報告自行放行。

兩個獨立解析方法在本輪未進入選擇，無實際同資訊比較；原凍結實作是在各自枚舉 97 候選後核對選定 action 與該選定精確區間，不是逐一執行所有未選 profile。因切點失敗，本輪沒有資格判定 stable gain、false-link harm、泛化或策略。唯一裁決 **NO_ADOPTION / EFFICACY_UNKNOWN**；AL-1.4、既有正式架構、M1/M2、First Mind/First Genesis 與所有 HOLD 不變。

## Authorized original-receipt backup (2026-12-26)

The owner subsequently authorized complete necessary research backups. All six unchanged originals from the failed attempt (including empty stdout/stderr) are now preserved in `receipts/` on this dedicated branch after independent recorded hash/size/mode/allocation checks. The aggregate-only parent and private originals remain intact. INVALID_INCOMPLETE remains the result; no correction, rerun, or main change was authorized by this backup.
