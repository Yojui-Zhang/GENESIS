# W02-G — actual nonnominal own receipt and exact live hooks

**有限世界接口工程 PASS；真 partial receipt→合法煞停→真採集。** 不是新的接觸物理或因果歸因、學習、回復策略、公平或正式權威。Central 4bac88164d006f1241566e06d07387a398843e91，base2486c0c98e715bd1943bfffecce0d56123094bd6，prereg7465e1fd0d813d0fdd7277598858f59c1cd43571，candidate4a4ab1fbab43b268578a342f8d7e7e48dcc6608a，remote freeze e8c1baf806d9dccf8bbd3e9a8c8187b32aba51b7。一次 project-free preflight+一次實際 exit0，未重跑；Codex/三 native Dot paper+兩 exact static reviews、兩 independent raw reviews、root核對均通過。SAA contact/partial/attribution prior sealed; D/E 不改。

## Actual movement, receipts and effect
兩根 B INIT 及首份真 MOVE Proposal 全欄等值，沒有獲得 peer/cause。q64 position / q/s velocity:
| cut | blocked | clear |
|---|---|---|
| t1 B MOVE | x1/v32 MOVE_PARTIAL, stock(None,None) | x2/v64 MOVED, (None,None) |
| t1 A H | x17/v32 H_NONSTATIONARY | x22/rest HELD |
| t2 B H | x1/rest BRAKED, (0,None) | x2/rest BRAKED, (None,1) |
| t2 A H | x17/rest BRAKED | x22/rest HELD |
| t3 B C | L NO_STOCK/0, (0,None) | R COLLECT_GRANTED/1, (None,0) |
| t3 A H | HELD, own R1, amount0 | HELD, own R0, amount0 |

實際 A/B 同質非彈性 solver 產生上述真位置與速度，沒有穿透、接面不算正重疊。B x1 與 L 正交1q、R正交0（face equality），x2 L0/R正交1；移動時不假冒 stock 0。A 可見自己的 R 庫存下降不等於自身取得（amount0）；A H_NONSTATIONARY / B MOVE_PARTIAL 只從本人實測位姿/速度與已接受指令判斷，不給 actor 碰撞責任/外力原因。兩根終端 Q15：blocked reserve(2,2)+body4+R1+spent6，clear reserve(2,3)+body4+R0+spent6，L0/未釋放0。未加虛構補給、能耗或策略；固定 H/C 是最小接續，不是新恢復選擇機會或最優性。

## Actual denominator and callback bridge
2 roots,6 true solver_start/return/precommit/commit，12 actor steps/selector/accepted Proposal/bind/fresh/receive，4 INIT/8 adjacent continued own sources/4 strictly actual terminal receive, 4 future UNKNOWN。28 actor physical raw hex→q64/AABB cuts、strict rest and margins independent rederived，12 upkeep+2 collection events，各非負Q15。2 MOVE=1 MOVED+1 MOVE_PARTIAL；8 H=4 HELD/3 BRAKED/1 H_NONSTATIONARY，2 C=1 NO_STOCK+1 COLLECT_GRANTED，0 NOT_ELIGIBLE/0 release。每 root 順序為 actual selector(one Own)→gate.submit accepted exact Proposal→bind hook(該一 Proposal)；兩票 seal→true solver→actual geometry/classification/staged ledger→actual gate.finish/committed world/ledger/current→receive hook(該一 actual Own)。Raw 12 組 callback→accepted→bind 及每一 actual commit 後 receive 值與順序完全符合；同 Python object identity 由凍結靜態 assertions/Diagnostic 也強制驗查（raw不能獨立證 pointer identity）。無前置假 accept、no terminal omitted 或额外 solve。兩獨立原件重建未 import/run gate 或 solver，未依 summary 判斷。
可供 E05 的明確 stage-local trusted evaluator 入口：`research/rd02/W02-G/experiment.py::run_world(scenario, actor_b, *, label, actor_a=allowed_command, on_accepted=None, on_commit=None)`，selector(Own)返回 command；兩個可選 per-route maps 對應 callback(accepted Proposal) / callback(committed Own)，本次 Diagnostic 真實行使所有 hooks，next source 僅 prior receive。01可在獨立候選使用此接口/數值域，不能聲稱任意 command/任意非標稱情形支援：G 固定3拍且只接受明確實測域，超域保留 raw、停止/UNKNOWN。正式 authority/hostile in-process isolation未證。實際01未參與；此固定診斷沒有有不同成本的恢復選擇，不為 E05 再跑固定 G，先做窄合法收件／後續真決策才另驗。

## Actual cost / custody
Outer .576s/worker .409528084s/worker RSS35328KiB; outer RSS unavailable. Cost ns solver8080033, projection5323576, admit710917（包括 callback record output，非純gate運算）, callback194739, hooks73309, ledger174387, settlement91563, root residual6445304；root sum21093828ns, not full outer wall. Actual28774B, JSON28636B, 78JSON/80lines max1346B；6 originals33524B logical/57344 allocated；121 source hashes check pass，全部資源在預登限。六新原件另推：
```
86b8c7c2db0ed53fd2d6f8ff4ef70ba8acb2f90b2c315952f9cad6eba8fd5d33  custody.txt
dfba5d3eafd25fb445585d22c2ad8a2226a2e2d312faaaf4747935e2181c1cb6  actual.log
fd65d75a49dc267a79d5ad615cfdeeae50dcef12c4f3c9f7c69828ab3e256624  execution.txt
398f846344a51ce37da4a0b61f8918c567c54fdfa86dceb6fbb8b19b911f460f  preflight.log
605f595fa6eeffbef41b9463d30a8c122edd58e14082620084e6365d48db7a5d  outer.txt
50d6e1248ceb0c92133e3248eabc3b72fbeec9eec317bae4fb3296676a55167d  source_check.txt
```
H/F retain prerequisites, await actual next consumer need. No main/RD01/shared/AL/HOLD changes. No formal First Mind/Genesis claim.
