# W02-D — genuine mutually exclusive world actions / live gate

**有界世界工程 PASS：真實三拍機會成本反轉及兩類即時准入負控。** 非策略、學習、一般公平、長時穩定或正式權威驗收。主控48a3abe01bbf26368640ff963d974e53be9a8c4f、bec3394806949f5a84c3360c0ad01642de1ba567；base20c5f82873d5dc23f71af68ca458696b75cf9299、prereg14d9788143fc15a23360f8ff3607eca27e0a76b2、candidate5d273287e3ede15e3b838b5bca0a51a3099ab19b、remote freeze a06273078849f47232bf146d5e3ec798700b63a6。唯一 preflight/actual 均 exit0，未重跑。Codex 架構/靜態反審、三 native Dot paper 與兩獨立 exact candidate reviews、兩位獨立 raw audit、根重建均通過。

## Actual choice and counterexample
| root/arm | A/B grant | A/B final reserve | L/R final |
|---|---|---|---|
| near stay |3/0|5/2|0/1|
| near move |3/1|5/3|0/0|
| far stay |0/3|2/5|0/1|
| far move |0/1|2/3|3/0|

每根 body4/spent6/unreleased0，Q18全守恆，無出生死亡；預置供應不是回收。B 的四個 INIT Own 完整等值（初始L1/R=None），near/far stay t1 同實際合法 proposal、同本人 source，真回條 NO_STOCK/0 vs COLLECT_GRANTED/1。near B move−stay **+1**、far **−2**；互斥 MOVE/H 佔用兩拍而非虛構資源費，生存成本每拍相同。固定診斷策略，非已學得選擇器，不把未選臂的實際結果交給 actor。不同根各臂各自實際運行，事後對照，非同世界的兩種未選結果。

實際 B MOVE 後 x2q/v64q/s，R幾何正交2q而 moving stock(None,None)；H 後保持 x2q/v0、實際 R stock1；t3 R grant1，fresh R0。真 MOVED/BRAKED amount0；非採集拒絕。L/R 端點零重疊判不可達，actual pre/return AABB、rest 共同決定是否可採；near stay t1/t2兩次 NO_STOCK amount0、釋放後 L1，保留時序。Own 11欄、local_stock pair(L_or_None,R_or_None)，command echo／真姿態速度／reserve／實際 amount/outcome，ray None；只交該人，root/peer/arm/兩區未觀測庫存等評估資訊不交 actor。0與None分離。8 終點 future UNKNOWN，未驗真正選中 ray。

## Denominator and live rejection
4 roots、12 solver_start/return、24 object steps/actual proposals/fresh、8 INIT/16 adjacent links；32 live submit attempts=24 accepted+8 diagnostic。56 actual actor physical cuts（28 cuts ×2，raw hex→q64/AABB/margins/rest 無碰撞），100 Q18帳本 appearances=84 primary+16 reject snapshots，52 staged events=24 upkeep+20 collection+8 release；20 COLLECT=11 grant/3 NO_STOCK/6 NOT_ELIGIBLE，2 MOVE/MOVED、2 H/BRAKED。
4 t1 alternate legal command after B accepted → DUPLICATE，4 t2 valid outer tick、actual nested t0 stale Own before B accepted → WRONG_TICK。同一活 gate 拒前後世界完整 JSON（code compare；raw留前後 SHA 相等）、ledger、sources/accepted/sealed/settled、solver_call/solver/fresh counts不變，沒有額外物理或回條，只有實際 sealed 命令進真 solver。兩位獨立 raw reviewers 只讀重建 geometry, gate/counter, real events/ledger, complete own source and paired effects，未重跑。此狹義 trusted evaluator in-process gate 實際負控，不證 OS 隔離、native authority 或所有錯誤已測。

## Cost and original custody
Outer .705s、worker .509818163s、RSS35184KiB、outer RSS unavailable。實測非重疊 admit1922678ns（含診斷快照/比較）、solver20871277ns、projection13353617ns、settlement87337ns、ledger590689ns，合計36825598ns；outer其餘未分類，不把加總當整體，也不以小樣本做性能宣稱。actual49530B，JSON49394B，66 JSON/68 lines，最大1276B；六本批原件54280B logical/77824B allocated；121 source hashes覆核一致，資源界限通過。
```
69e22d6e4d819b7e9a6d51c7ea6ac19de2ffb7cc34407fe90ae3fd7976af749f  custody.txt
dc47e8361d569c3f1d5ffcb8107f0011375315f9b3a7fd995d1eafd41ab6b873  actual.log
46acb65f525e320fb88650c49727bba603d210724502bf528ceecb20c0d525d3  execution.txt
398f846344a51ce37da4a0b61f8918c567c54fdfa86dceb6fbb8b19b911f460f  preflight.log
c6638fa10a11e7a3be12b15b248fc399feb97844c29e7559beeaa2203fe7237a  outer.txt
da9ec54656e2bfbbd8c7563327c6148891cb9d2db345162c7114559ccaa79ae3  source_check.txt
```
## Handoff
C 重用 A/D 分項成本，本體 solver 尚未證重大瓶頸，長時/生命事件/規模 UNKNOWN；勿為填數跑無決策價值長程。E 依中央 bec3394 研判同一世界共同一次真採集後，在後續三拍仍存在互斥選擇，並保留同全合法史但未見變化的真反例；D 的初始相等及固定三拍不足以聲稱先前經驗的價值。D gate 設定域僅2人/3拍及此固定語義、不是正式 API；E 需窄化適配後真實 callable，不假稱 D 已為01 live consumer。01 私有認知由01自行開發。main/RD01/shared/AL/HOLD 未動。
