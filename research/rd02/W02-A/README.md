# W02-A 四個體有限共享資源與世界側仲裁

**PREREG / NOT RUN / 未實作、未預檢、未執行。** RD02 分支 `dot/rd02-world-evolution` 基準 `7bccbbd5d51461bff8a86d90dbcdcc1f3bd2f501`；[主控派工 21:05、23:24](https://github.com/Yojui-Zhang/GENESIS/blob/a6d40ff867799038f11acb75ce87aeee5fbc17c4/docs/DOT_RESEARCH_CONTINUATION.md)。依 AL-1.4、AGENTS、HANDOFF、PROJECT_PLAN、I1_AUTHORITY，僅寫 research/rd02/W02-A/。Codex 唯讀規劃、三位原生 Dot 實作可行性／科學／技術反審，根 Dot 採有限預登；候選版本另獨立反審並凍結推核才執行。未宣稱 Gemini 審查。

## 問題與來源
RLC01 A-first 真實雙人分配，問四人同拍競爭是否有 ID 或遍歷耦合、確定輪替對最差個體的差異；只限世界資源裁決，非統計公平或學習採納。RLC01 RESULT 基準7bccbbd、BL01 RESULT safe aggregate 172b845a2d78dec241ea17f2f1dd682740be4f50（唯讀核對）、MRT01 6e3b9e886f1be63af5eade30c67858ec5c27eaf0（超距拒絕）、FM01 187df37b24a238cd2f5a7a7bc8e7b5b1c25b1988（真幾何功能）；不重跑、不移用舊原件。重用 ReferencePhysics/Geometry、RLC Own 型別及既有 guard，不能直接沿用其固定 A/B/D/C、時序與 Q29 帳本。

## 固定全因子
- 4 個動態 box，q=1/64m、dt=1/32s、half8q 各軸、mass1、restitution0、drive64、無重力、地面、旋轉、關節或形變、scale1、零初速角速。槽位 x=(0,22,44,66)q、z=64q，正常 y=0；抽象有限採集區 AABB (-8,-28,56)–(74,-12,72)q，非新增物理物件。實際 ReferenceGeometry 來源與返回均需 x/z 正重疊且 0<=actor lower_y−region upper_y<=8q、前後靜止；正常 gap4q。D 場景四槽 y=16q，gap20q，場景 D 非個體 D。
- S pool1+預置未釋放庫3，末尾 t1–3 各釋1，下一拍可用；F pool4+未釋放0；D 同 S 供應但全遠距。每 root 初始每人 reserve5/body2、spent0，Q32=Σreserve+Σbody+pool+未釋放+spent 非負整數，4拍。有限預置供應不稱死亡回收。
- FIXED ring ABCD；ROTATE 同 ring 左旋 t−1 再過濾 actual eligible。槽位身分對應 ABCD/DCBA；world.objects 及 proposal 枚舉槽序／完全反向。排序規則本身不受遍歷影響。3×2×2×2=24 roots，96 solver、384 真物件步/提案/fresh回條，96 INIT Own。無 seed 或 rerun。

## 時序與收據
每 actor 只接本人 committed `Own(id,tick,reserve,alive,pose,velocity,local_stock,ray,previous,outcome,amount)`。來源 tick=t−1、INIT/NONE/0；pool 只在實際前切幾何可達且靜止時提供，否則 None（非0），ray=None 未觀測，本案無渲染。固定診斷規則各自以 own packet 提 COLLECT，綁 id/tick；stock0 或 None 仍提出，是固定診斷，不是最優策略。物理 HOLD Keyframe(time=0,velocity=ZERO), motion_start=(t−1)*dt。全4份獨立 precommit 必須在唯一 ReferencePhysics.step(copy,(t−1)*dt) 前封存，拒漏或重複且原 world 未改；實際返回 pose/velocity/AABB，前後可達均須實核，不使用預測取代。
唯一 staged world settlement：每人 upkeep1→spent（拒絕亦付），逐項核 Q32；既定順序過濾 actual eligible，每人最多一次 pool−1/reserve+1 grant；合格空庫 NO_STOCK，不合格 NOT_ELIGIBLE，amount0；成功 COLLECT_GRANTED/1。S/D 末尾 t1–3 預置庫轉1→pool、驗證後原子提交。fresh Own tick=t previous=COLLECT，實際返回及本人 outcome、amount、reserve、合法 settled stock；隱藏真值、其他人的私史或提案、未選結果、場景、仲裁內情不交 actor。前切來源不可補寫，真零位移/速度/stock0 與未觀測 None 分開，下一拍本人 fresh。非正式權威/OS 隔離 actor 的證明。
記錄 root/tick/slot/traversal、source/fresh Own、precommit、實際 solver pose+velocity（hex/q64）、AABB/reach、eligible 集合、分配序、每人事件、staged/committed ledger；solver、投影、結算/帳本分項非重疊時間，wall/RSS及日誌。原件足以獨立重建。幾何不符、漏或重複扣/領、負值、不守恆立即 fail closed。

## 事前算術（非實際結果）
| 場景 | FIXED grants ABCD | ROTATE grants ABCD | 終局 |
|---|---|---|---|
| S | 4,0,0,0；reserve5,1,1,1 | 1,1,1,1；reserve2,2,2,2 | reserve8/body8/pool0/unreleased0/spent16 |
| F | 1,1,1,1；reserve2,2,2,2 | 同 | 同 S |
| D | 0,0,0,0；reserve1,1,1,1 | 同 | reserve4/body8/pool4/unreleased0/spent16 |

各 S/F root 4 grant、12 NO_STOCK；D 16 NOT_ELIGIBLE。各8 roots，總64 grant/192 NO_STOCK/128 NOT_ELIGIBLE，384 upkeep、48 release；沒有死亡/出生，後4拍未知。12 對 traversal、12 對 ID-slot、12 對 method；reverse traversal 的 per-ID result、同物理同 eligible 必須一致（真枚舉與成本除外）；S 固定首位 ID 永遠 A 且 slot0↔slot3，輪替每人/槽1；F/D 方法結果一致。S 最小成功數0→1，總 grant4、spent16、合法物理相同。否則不歸因，留反證/UNKNOWN。
科學反審：單拍供給或週期4固定相位仍可能讓 rotation 偏單一 ID，不能一般化公平；固定診斷策略且兩法均解析可預測，無學習優勢。技術反審：非重疊固定幾何、真前後切、先封提案，勿將 solver 遍歷差誤算成仲裁偏差；舊 runner 不自含外層 timeout，必須硬界限涵蓋兩 phase。若無新決策價值 DEPLOY NOTHING，不擴仲裁矩陣。B 重用真 source/precommit/fresh 並獨驗資訊邊界及重複拒絕；C 先重用足夠真成本。

## 予算及停損
RLC01 runner 與 immutable `research/i1_cloud_integration_review/run_passive_check.py::boundary` SHA256 6a8d8a6bf6a42c7deb9d69deaea82438409aac2152654c51bcdf6b15374c82e1；physics.py 98ef9cb3caeba7357c4e4bb2fb3e18c751a5eb9561e4739986e0df83a8ed089b；geometry.py 4a4ec3ebda2fddf18027df90da6e8eddb82c1163145892fa5605ba46d218c8e2；contracts.py bdb992a201e57173e9d9027c1a3f1cfecc9f522f02812a0430a9f4063002c8b3；RLC policy.py eeabade54f7cd99543bff5bb264ff47fd38632b2d0f24b8b22bdeb04c437221c。完整源 hashes 在 freeze。
固定既有 runtime /opt/codex/runtimes/codex-primary-runtime/dependencies/python/bin/python3.12；3.12.16 NumPy2.3.5 Pydantic2.13.4、CPU0、bwrap、prlimit、libseccomp 靜態在，未證隔離生效。預登 push→候選 commit/push→獨立反審 freeze/push→一外層硬截止≤25s：一次 project-free preflight，至多一次 actual；單CPU AS512MiB FSIZE512KiB NPROC/CORE0，bwrap source/runtime唯讀，clearenv、guard no child/socket/exec；actual主動 log cap448KiB，成功preflight≤4KiB；metadata≤128KiB。失敗亦每檔≤512KiB、總≤1MiB；preflight 非0/超限不跑actual，任何 real run failure/timeout/gate fail 留有界失敗、未測分母，不補造、不重試或換環境繞 guard。repo外空目錄保管原件及hash，RESULT/本批適格新原件分開推02，不推舊raw或憑證。
無模型、資料下載、GPU、渲染、真代理複製、IPC、P1/J2/DB、正式部署或 A–C/HOLD 解除。main fcbde6610abfccebcaf9d721c39286f4e956f990、RD01、共用程式不動；不聲稱正式 I1/I2/First Mind/Genesis 通過。
