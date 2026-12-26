# W02-D — 真實互斥行動與採集機會成本

**PREREG / NOT RUN.** RD02 base 20c5f82873d5dc23f71af68ca458696b75cf9299；central 48a3abe01bbf26368640ff963d974e53be9a8c4f（後續637bad07dff5a4bc539a165fe9b8415f649bb7de 確認 B/C/D 隊列）、A/B 已結案，不重跑。Codex 架構反審 GO；3 native Dot（實作可行性、科學、技術）紙面審查 GO；僅 D 研究目錄，候選另 exact freeze/review。先做 D 以實際有代價選擇供未來01候選，再評 C 真實成本重用，勿冗跑只為填數。

## Single decision
相同本人合法 source、真正互斥停留採集與移動/煞停占用兩拍，所處環境能否改變實際機會成本的正負？不另造能耗、獎勵、個體私腦、學習或社會演化；兩臂固定診斷，只證三拍有限世界，非策略最佳或永遠失敗。D 另檢 B 離線准入邏輯在真 solver 前的兩個必要負例，不冒稱 B 已是在線 gate，無新共用框架、正式權威。

## Fixed conditions
2 equal dynamic boxes q=1/64m, half8q各軸, mass1, drive64, restitution0, dt=1/32s, zero gravity/no ground, zero rotation/initial velocities, static shape. A x−22q（near）或−44q（far），B x0，y0 z64。L AABB x[-30,-6], R x[8,30]；兩者 y[-28,-12], z[56,72]（抽象採集區，非額外物件）。每拍 actual ReferenceGeometry AABB，X/Z 正重疊、0<=minY−region_maxY<=8q；只在該切點實際 rest 才公布該區 stock，採集須前/後同一區、同位置、皆 rest，一區才可領，若多區 fail closed。A近 L overlap16q，遠兩區皆無；B x0 [-8,8] L overlap2q、R0，x2[-6,10] L0、R2q，face equality不是重疊。箱間 gap近6→8q，無碰撞；必驗真返回，不取目標當物理結果。

每 root 初始 reserve A/B=5/5, body2/2, L1、R1、有限未釋放2、spent0，Q18。t1/t2 末各釋1到 L，下一拍可用；非死亡回收。每拍每人 upkeep1 即使拒絕、移動或煞停，不新增運動費。A固定 COLLECT×3；B stay=COLLECT×3 或 move=MOVE,H,COLLECT。每 root 獨立開始，4 roots=2根×2臂，3 ticks。兩臂 actor 只接本人 Own + 自己固定診斷命令序列，無 root/arm/peer hidden/未選結果，所有 B INIT Own 同值，L1/R=None。命令經唯一 gate 封存後才用於真 ReferencePhysics.step，COLLECT/H 指令速度0，MOVE=+1m/s x，motion_start=(t−1)dt + 單 Keyframe；drive64×dt=2m/s。事前預測 MOVE 後 x2q,v64q/s，兩區 stock None（moving）；H返 x2q,v0，L=None/R1；t3 R真領。MOVE與H 非採集，實際 fresh outcome 分別 MOVED/BRAKED（僅當實際位置速度驗證），amount0；不得稱採集拒絕。

## Live gate and causal custody
Local `Own(id,tick,reserve,alive,pose,velocity,local_stock,ray,previous,outcome,amount)` 11-field narrow variant, local_stock immutable (L_or_None,R_or_None)，區域標籤固定、ray=None 未觀測。Trusted evaluator context root/route；all actor-visible payload only own。每份獨立 proposal (id,tick,command,source) 綁同本人完整上拍 committed fresh or INIT、strict types、不重複同拍、commands COLLECT/MOVE/H；兩合法提案先齊備、唯一 seal 取得實際命令，真正 solver 一次、以其返回 geometry 及 staged ledger 原子結算後才交付 exact fresh；帳本與事件留 evaluator。A先B後，每人付 upkeep，COLLECT actual eligible且 stock>0 grant1，空庫 NO_STOCK，不可達 NOT_ELIGIBLE。釋放在末尾，S式拒絕後 fresh stock 可以正值不等於實際 grant。
每 root 兩個**實際 live**拒絕，不 copy-only：t1 B合法接收後，用同 source/tick、另一合法互斥 command（stay→MOVE / move→COLLECT）再提，指定 DUPLICATE；t2 B 尚未接受前，用當前正確 outer B/id/local tick/合法 command，但帶 t0 真正 B INIT source（內部 tick 過期），指定 WRONG_TICK。拒前後完整 gate/accepted/seal/settled、現存 world JSON/ledger/fresh和solver counters 一致，無額外 fresh/step；實際 rejected 提案不送 solver，不納入真24分母。未選替代只構造拒絕診斷，不生成替代 outcome。若其中任一拒絕失敗，停止並留反證，不補跑。

## Exact expected counts (not observed)
| root / arm | A grant | B grant | final reserve A/B | L/R |
|---|---:|---:|---|---|
| near stay |3|0|5,2|0,1|
| near move |3|1|5,3|0,0|
| far stay |0|3|2,5|0,1|
| far move |0|1|2,3|3,0|
每根 body4/spent6/未釋放0，總Q18非負。B move−stay near +1、far −2；全部 B same initial legal input，不把世界根或未選結果餵 actor。A/B actual 12 solver、24 object steps/proposals/fresh、8 INIT、16 continuity、24 upkeep、8 release；20 COLLECT=11 grant (A6+B5)/3 NO_STOCK/6 NOT_ELIGIBLE；2 MOVE/2 H，8額外 live rejects (4 each)。無出生/死亡（未覆蓋），post-horizon unknown。初始等值與實際相反效果是新世界機會成本反證，再次強調不是01學習器。每 root 逐 tick log 真 source/precommit/reject、actual solver 返回 pose/velocity hex/q64/AABB、actual current reach+rest、staged per-event ledger/Q18、command echo/actual own fresh、完整分母；比較根/臂由 evaluator 完成。分別量 admit/solver/projection/settlement/ledger非重疊與未分類 wall。

## Resource limits / stop
同 A runner、immutable guard，pre-register/push→candidate/push→exact independent reviews/freeze hash/push→一次 preflight+至多一次 actual，共外部24s TERM+1s KILL，單CPU，AS512MiB、FSIZE512KiB、NPROC/CORE0，active JSON128KiB；preflight成功≤4KiB、metadata≤128KiB，總≤1MiB，失敗維持硬512KiB。只使用固定 cloud pinned runtime、無額外模型/套件/網路/IPC/DB/P1/J2、高權限或 formal adoption；輸出 repo 外新空目錄，本批 result/適格原件各自 push。任一實際幾何/源欄/拒絕原因/狀態/分母/守恆/budget 不符即 INVALID_INCOMPLETE/反證，勿重試、調參或繞既有 guard。D 短 3拍、A短4拍；C 重用 actual 成本，不做 scale 或長時宣稱，僅有具體新長時決策缺口才另行 prereg。main/RD01/shared/HOLD 不動。
