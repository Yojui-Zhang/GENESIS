# W02-E — real prior receipt and continuing live own callback

**有限世界接續與實際機會成本工程 PASS。** 非正式系統驗收、歷史優勢、01實際消費或學習。Central bec3394806949f5a84c3360c0ad01642de1ba567、935c4e290901517903d76c98075a3b4f6bbababb，base6606dd8402c94edb6c6a58ab32383886e9fb479a，prereg b6f095726004f13b12d0500aca5af272a634de62，candidate c9a1174da68fd1f17f76fee4fda5fadea8f77571，verified remote freeze 51063e0c9469f960599210382bce7037cb63e7b6。唯一 preflight+actual exit0，沒有重跑 D/A/B/C，D helper SHA ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e 未變、只安全載入定義。Codex architecture/reverse、native Dot independent paper/exact reviews、兩位 raw auditors 與根直接核對均 PASS。

## Actual prior experience and remaining choice
每 root 相同持續世界先真 t1 COLLECT，實際 fresh 交給下一 cut own-only callback；後三拍仍容許 stay C/C/C 或 MOVE/H/C，兩臂各自真運行。A近持續採集 N、A遠採集 F、A近 t1 真靜止等待 HELD 後開始採集 H。

| root/arm | A/B whole grant | B post-t1 grant | A/B final reserve | L/R final |
|---|---|---:|---|---|
| N stay |4/0|0|5/1|0/1|
| N move |4/1|1|5/2|0/0|
| F stay |0/4|3|1/5|0/1|
| F move |0/2|1|1/3|3/0|
| H stay |3/1|0|4/2|0/1|
| H move |3/2|1|4/3|0/0|

各 body4/spent8/未釋放0/Q19。B post-t1 move−stay 實測 N **+1**、F **−2**、H **+1**。真移動占用採集時間，沒有新增虛構費/回報，未選臂結果不送個體。H root A stationary H 已核前後同位置/速度0、HELD amount0，不偽稱煞停或同行移動。B 真 MOVE t2 x2q/v64, moving (None,None)，H t3 x2q/rest R1, t4 真 R grant/fresh R0。無自然死亡/出生；生命事件、長距離/長時/同行搬遷仍 UNKNOWN。

**Natural complete-prefix counterexample:** 六根 B INIT 和 t1 proposal 完整等值；F/H 四根本人實際 t0 Own→t1 COLLECT→t1 fresh (reserve5,L1,RNone,GRANT1,rest) 全欄相同。F/H stay t2 的完整合法 source/proposal 同值，真 fresh F grant1/reserve5、H NO_STOCK0/reserve4；同整段本人合法歷史仍不能確定未見競爭者後續選擇。N t1實際 deny/current Own 已含最新結果，不能宣稱 private memory 勝 current-only。固定診斷 callback 只用本人 time/command sequence，不稱自行覺知或最佳策略。

## Actual callable and denominator
`research/rd02/W02-E/experiment.py::run_world(scenario, actor_b, *, label)` 為受信 evaluator stage-local research entry；A固定診斷 callback、B caller 提供 Own→command function，每一步只傳不可變完整本人 Own，返回唯一 command，真正 gate.bind source/tick/route、兩人 seal→一次 solver→commit→下一步 callback。48 actual invocations (each actor24) and 48 true returned commands, 24 precommit/solver_start/solver return/settlement; 48 actual object steps/proposal/fresh,12 INIT/36 next source links,12 terminal next UNKNOWN。No old diagnostic re-run. 108 actual physical actor cuts raw hex→q64/AABB/margins/rest，54 noncollision cuts，166 Q19 appearances nonnegative；106 events=48upkeep+40collection+18release。40C 24grant/8NO_STOCK/8NOT_ELIGIBLE；3MOVE/MOVED,5H=3BRAKED+2HELD；48ray None；6denial後釋放、fresh L1（不等於本人amount）。兩位原件獨立標準庫稽核，逐 callback/commit/solver/ledger 核實，未依 summary 或重跑。
E gate 窄 B 可用 phase/domain：t0 C；t1 C/MOVE；t2 after MOVE H otherwise C；t3 C。未測自由任意動作或非標稱接觸結果，若實際不同名義結果則尚不能以本版處理。D 的拒絕已封存，不重複。未有 01 bind/receive hook 或 live 01 消費：依中央935c4e2，01若在其獨立候選接入，bind 僅在 actual gate.submit 成功後取 exact accepted Proposal；receive 必於 gate.finish 且 world commit 後取 actual single Own（含終點）。不把 callback choice 當 accepted 或在下一次才補末尾。E freeze 不動；01可獨立接線、不可傳 root/peer/evaluator audit。此現有可接 callable 非 hostile process isolation、正式 authority 或完整自由 API。

## Cost & custody
Outer .754s、worker .541297697s、RSS35328KiB、outerRSS unavailable。callback138124ns、admit1601387ns、solver32656102ns、projection21289597ns、settlement484415ns、ledger1118435ns，sum57288060ns，outer其他未分類，不作scale推論。Actual log87320B（JSON87183B，159JSON/161lines，max1165B），6 files92070B logical/114688 allocated，121 source hashes reverified。
```
25ed62f92d79386f6d561ae3eef8602f4b516c2bb0786da2f19e7ab42e836865  custody.txt
8bacd0dd8def5c735d289469595752f79489580b88f284fd1431f569379f0f9e  actual.log
70c5e02c45013b6aa8d29bef4bb5c03b1dfac5e11aa7d7e3a0941352562ec45f  execution.txt
398f846344a51ce37da4a0b61f8918c567c54fdfa86dceb6fbb8b19b911f460f  preflight.log
ce1b368be18dd37bee9c979c9a9d5f229cd3c745d92756c1e1d9a8f66d785c33  outer.txt
bab212f9542883ef4788359c1bb0c1007140da44d324b07c378167977c9f4343  source_check.txt
```

## Disposition
E provides actual legal next-decision timing and finite world opportunity source for central/01 independent integration; no actual adaptive actor yet. F depend on E02 actual consumer value and natural matched-current different-history opportunity, G distinct nonnominal actual outcome/partial MOVE truthful receipt only when real consumer needs that path; no restart of E. No main/RD01/shared/AL/HOLD changes.
