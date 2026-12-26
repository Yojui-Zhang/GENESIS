# W02-E — 一次真回條後仍有完整後續互斥決策

**PREREG / NOT RUN.** Dispatch bec3394806949f5a84c3360c0ad01642de1ba567 00:11/00:14，base 6606dd8402c94edb6c6a58ab32383886e9fb479a，D actual e05a7fe1501c1628e1342e43419512bf99febde9，A/B/D sealed, C standalone long run DEFER。Codex architecture GO for prereg, 兩位 native Dot independent paper PASS；實作可行性核對另記。只寫 research/rd02/W02-E/；不重跑 D，不修改共同核心/01/HOLD/main。

## Decision and minimal live callable
D三拍只有初始選擇；E 問先經歷一次本人真採集後，同一未重置世界還有足夠三拍完成兩條互斥且有實際代價路徑，能否提供01未來 live consumer 所需真實世界接縫？另留「相同完整本人合法歷史仍異果」的自然 counterexample。**不證明 outcome 已被診斷策略學習使用、策略最佳、private-history 優勢、主觀意識或正式權威**；current-only 可見最新回條，01認知仍獨立。
E-local callable `Own -> command`，逐 actor 每拍只向 callable 傳 immutable 本人完整 current Own；固定診斷 arm/schedule 可為 callable 自身設定，但不提供 root/scenario/peer/ledger/hidden future、全文待提案、未選結果。先真正 t1 joint commit and fresh，再調用 t2 selector(own)，不得事先產生完整 proposal 或把 archival replay 當後續同一世界。每個真 cut 每人一次 callable 回唯一合法 command，由可信 evaluator 組(id,tick,command,source)並以 D 窄 Gate 同域核對/封存兩份→唯一真 solver→實際結算→本人 fresh，直到下一取樣。提供 stage-local world runner 可接受合法 own→command actor callback 的窄入口；只跑本輪固定診斷，不建通用 broker 或跨進程 authority，不修改 D 明確凍結檔。D 已真測 duplicate/stale，E 不重複負例面板；本輪新增合法 H 靜止等待與從移動後煞停區別。無 actual 01 strategy 或 consumer 參與，不能聲稱其已消費。可信 route 同值跨根 provenance limitation 保留。

## Exact geometry and world
沿 D exact positions/ReferencePhysics (q=1/64m, dt1/32, two dynamic half8q box, mass1/drive64/restitution0, gravity0/no ground/rest/rotation0)。L x[-30,-6],R[8,30]；兩區 y[-28,-12] z[56,72]。A近 x−22，遠 x−44，B x0，y0/z64。X/Z positive overlap 且 Y gap0–8q，stock 只在當前 actual rest 且 actual reach 時揭露該區，否則 None；collection source+return同區、同 pose 且雙 rest，A先。端點接面不算。MOVE +1m/s 只經 sealed command 真 solver x2/v64，H下一拍 x2/v0，最後 COLLECT R；COLLECT/H target zero。H at-rest source/return pose same+vel0→HELD amount0（A於H根t1）；H after move actual stop→BRAKED amount0；MOVED只在真結果成立。No synthetic ray，D Own 11欄窄型別 local_stock pair(L,R), tick0..4, proposal tick0..3, L cap4/R cap1，ray=None。
初始兩人 reserve5/body2，L1、R1、預置3、spent0，Q19，upkeep每人每拍1；t1–3末各釋放1到L、下一拍可用，有限外生庫非死亡回收。N root A近 C×4，F root A遠 C×4，H root A近 t1 H(HELD) then C×3；B所有 root common t1 COLLECT，後續三拍 diagnostic stay C/C/C 或 move MOVE/H/C。6 independent roots（3場景×2臂）各4拍，每個 root 持續不重置。H根只驗實際等待→採集之規律變化，未驗同行真搬遷，留 UNKNOWN，不擴案。

## Preregistered arithmetic (not measured)
| root arm | B t1 | B post-t1 grant | final A/B grant | final A/B reserve | L/R |
|---|---|---:|---|---|---|
| N stay | deny |0|4/0|5/1|0/1|
| N move | deny |1|4/1|5/2|0/0|
| F stay | grant |3|0/4|1/5|0/1|
| F move | grant |1|0/2|1/3|3/0|
| H stay | grant |0|3/1|4/2|0/1|
| H move | grant |1|3/2|4/3|0/0|
每根 body4/spent8/未釋放0,Q19。N/F/H post-t1 B move−stay gain +1/−2/+1；所有六 B INIT 和 t1 proposal 完整本人等值。F/H B t1 實際 fresh 同所有11欄，reserve5、own L1/RNone、真 GRANT1/echo C；t2 stay 仍同 Own/proposal 但 F grant/H NO_STOCK，不能由全合法前史確定將來競爭。N t1 actual deny reserve4，最新 Own 已含結果；禁止稱 private history 優勢。B move臂 t2 x2q/v64，moving local stocks None/None，t3 x2/rest，R1，t4 真R採集；未選 arm 不給 actor，無人工配平。
24 solver,48 actual object steps/**callable invocations**/proposal/fresh,12 INIT/12 source-init+36 continuity,48 upkeep,18 release;40 COLLECT=24 grant/8 NO_STOCK/8 NOT_ELIGIBLE;3 MOVE+5 H (3 BRAKED+2 HELD), 12 terminal next UNKNOWN。No natural birth/death. Each root/tick log callback timing/call binding, source & precommit, sealed commands before solver, actual pre/post q64/hex/AABB, phase costs, actual reports+staged ledger, own fresh, all counts and actual post-choice comparisons. Reject any extra/omitted call, wrong proposal/order, complete-history pairing failure, incorrect geometry/ledger, leakage or false source→result. Stop preserve partial, don't tune or retry.

## Budget and scope
Same guard/runtime A/D, stage-only E runner. PREREG push→candidate push→independent exact Codex/two Dot review→freeze source hashes/remote push→single project-free preflight, ≤1 actual; CPU0 AS512MiB NPROC/CORE0 FSIZE512KiB, outer24s TERM+1s KILL, active JSON192KiB, successful preflight≤4KiB, metadata≤128KiB, total≤1MiB. No old raw mounted or imported as new evidence. No new packages/model/network/GPU/P1/J2/DB/IPC/host settings, no former experiment rerun, main/RD01/shared/AL/HOLD unchanged. New result + own six bounded originals separately commit/push; no new physical after fail, all unknowns retained. Use measured cost, no claim scale/long-running or physics optimization. Next only central authorized F/G or legitimate distinct decision if assigned.
