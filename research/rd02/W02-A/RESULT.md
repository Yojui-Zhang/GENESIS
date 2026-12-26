# W02-A — bounded world resource competition

**工程結果 PASS；限預登有限供應/固定策略場景，非公平、學習、演化或正式採納。** 唯一 project-free preflight exit0、唯一 actual exit0，未重跑。主控 a6d40ff867799038f11acb75ce87aeee5fbc17c4，base 7bccbbd5d51461bff8a86d90dbcdcc1f3bd2f501，prereg 5d1909fb0bf7e78cc3260f052c4ff880451388a1，candidate 7e2af0b446a3079739facab150eaedd0815f03e6，remote exact freeze 69f1ed52209513ba3138c3e988f13cae68068e6b。121 source SHA 驗證一致。3 native Dot 靜態反審、Codex 規劃及反審、2 位獨立 raw auditor 與根重建；未使用 Gemini。

## Actual results
每表列各4根（2 ID-slot maps×2 traversal），4拍、4個體，所有同拍提案先完整封存才 solver，前後真幾何、同拍唯一結算，拒絕仍付 upkeep。每個 ID 取得量／終局 reserve：

| 場景 | 固定 ID grants／reserve | 輪替 grants／reserve |
|---|---|---|
| S 稀缺、已預置每拍一單位 | (4,0,0,0)／(5,1,1,1) | (1,1,1,1)／(2,2,2,2) |
| F 首拍足量、其後空庫 | (1,1,1,1)／(2,2,2,2) | 同 |
| D 全遠距 | (0,0,0,0)／(1,1,1,1) | 同 |

固定順位的優勢隨 A 身分從 slot0 移到 slot3；遍歷反向不改結果。S 輪替最差取得0→1、總取得4不變；F 初拍全領後三拍缺貨，D 全部實際不可達且4資源未領。S/F 終局 reserve8/body8/pool0/spent16，D reserve4/body8/pool4/spent16，未釋放庫皆0。無自然死亡/創建，釋放是預置有限供應，不是死亡回收。後續拍未知。輪替的優勢只在此供應相位；若每4拍同一相位才有庫存，rotation 仍可偏同一 ID。兩方法解析可預測，不做正式採納，無個體策略優勢。

## Actual denominator / independent evidence
24 roots、96 INIT、96 真 ReferencePhysics calls、384 object steps、384 完整 own source precommit/fresh；864 actor/cut 原始 float hex→q64/actual AABB/rest/reach 全一致，無重疊；1056 ledger appearances（24初始+96來源+816 staged events+96 commit+24 close）非負 Q32。816 events=384 upkeep+384 collection+48 release；64 grant、192 NO_STOCK、128 NOT_ELIGIBLE。36/36 matched comparisons（traversal/ID-slot/method 各12），24/24 root gates。2 位獨立 Dot 只讀原件標準庫重建，未依賴 worker summary、未 import project/重跑，均 PASS；根再次核對數量、來源相等及逐事件守恆。

F 32/32 首拍合法 source stock4→fresh stock0，後續 F source0=96、fresh0=128；S source1=128、fresh1=96/fresh0=32；D 128 source 與128 fresh stock=None，ray 全部未觀測；真零位移、零庫存與 None 分開。命令 echo、自己 pose/vel/reserve、實際 grant/deny 均保留。這是可信單程序內診斷提案/世界收據，尚未實際注入 duplicate 或錯源拒絕負例、未驗未選結果不洩漏或正式權威；留 W02-B 做窄准入，不把 A 的結構性唯一性冒充負例結果。

## Actual cost and custody
Outer 0.954s、worker 0.78923995s、worker RSS 34432KiB、單CPU、AS512MiB。Outer RSS unavailable（GNU time 不存在，使用 Bash time 實測 wall；未執行第一次工具存在性檢查即停止，唯一實際 preflight/actual 皆一次）。solver 197936625ns，projection 126005363ns（含 INIT），ledger 4079600ns，settlement 411403ns；合計328432991ns，其餘是啟動、檢核、trace 等未分類費用。solver 約佔整體 wall 20.7%，不能以此微小場景宣稱規模可擴展或物理瓶頸。C 須先評估是否需要較長的有效新場景，不重跑 A；現在 DEFER 物理最佳化。
340 lines/338 JSON，最大 line2086B，JSON325916B，actual326053B，六原件330810B logical/352256B allocated；均在限制。明確授權之本批新虛擬證據（無舊raw、權重、憑證）另提交 originals/，原始六檔 sha256：
```
153b3b569a937f3553a38e2345b81d7ef758fa24e379a8f0f28e14f580f0c73d  custody.txt
ceffc122b69d95cc0e91b555632b27e2a28ed7f6537ac1228ad3c4a943f8f386  actual.log
1b45878b2e6a65ce21ef740840a450c4119756a1855d6b0c47600a6587d39865  execution.txt
398f846344a51ce37da4a0b61f8918c567c54fdfa86dceb6fbb8b19b911f460f  preflight.log
7f65b3b3d1fa648858ebe180bec177fac4f3c62fee306ba7b9e29bb7e1a9d345  outer.txt
4f45be92b8f04f0932f0e4c7256e4f1698ab335f6837b985d5d220fc90e0672d  source_check.txt
```

## Disposition / next
Retain narrow rotation candidate for this specific repeated finite availability only; DEPLOY NOTHING formally. 02 main next W02-B reuse actual source/precommit/fresh, verify actor-local cut and one-proposal admission, actual return and explicit negative/unknown. 01 remains responsible for private cognitive consumer; no claims that static COLLECT policy is learning. C costs and bounded duration only; no P1/J2/DB/HOLD, shared/core, main or RD01 changes. A close and raw published separately; no rerun.
