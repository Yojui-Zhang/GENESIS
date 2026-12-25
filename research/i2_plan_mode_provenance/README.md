# LC01 · 同狀態 Plan 操作意圖在歷史中的可辨性

**事前預登，未實行／import Runtime、沒有研究程式。** 2026-12-25，主控與三 Dot。新獨立 branch `dot/i2-plan-mode-provenance-01` 自公開 main `fcbde6610abfccebcaf9d721c39286f4e956f990`，main 與 `dot/backup-i1-20261225-1600` 同復原點，其他研究分支不動。RS-A01 [限定收件](https://github.com/Yojui-Zhang/GENESIS/tree/a49e74ef70ff76964bc95294e0461e944529b0df/research/i1_risk_support_readout) 不是正式模型升級；此案不重做 typed risk、GC01/OC01 agent timing、KP01 keyframe 或 BP01 history 研究。唯一決策：在**實際已提交**且後世界值相同之 Plan 路徑，現有歷史能否區分 append 與 replace 操作意圖，足以供未來身份／記憶適用性判斷？僅 characterisation，不聲稱現在 replay 有缺陷，也不做修復／新 schema。

## 真實程式與可能反論

- [planning.py](../../genesis_lite/planning.py) L31–34、95–138：Plan mode append/replace；append deep-copy 保留 base objects 值，replace 從空物件清單重建。Group id 與順序決定 `g0-0`；[registry.py](../../genesis_lite/world/registry.py) L20–30 建 prototype，builtin box 不需外部資產。**兩路徑都可 new/deep-copy Python 物件，所以不能以 RAM object identity／constructor 次數推論個體生死或實體生命狀態**，同文字 ID／同值也不代表已證同一持續個體。这里只辨可見 command mode，別超出契約。
- [runtime.py](../../genesis_lite/runtime.py) L53–60、82–94：Runtime.apply_plan 真實 compile → validate → Timeline.edit（兩者 cause 都是 `plan`）及更新 `last_plan`。該屬性只是執行端記錄，L144–164 history save/load 走 Timeline，不以 last_plan 標註過往提交。
- [timeline.py](../../genesis_lite/world/timeline.py) L23–32 endpoint `diff` 按相同 object label/value、definitions/globals/order/regions 比對；L59–81 Event ID canonical SHA256(parent,tick,patch,cause)；L129–140 edit 驗 patch roundtrip、以 same ID dedup content；L146–197 dump 有 event、parent/keyframes/world cursor，load 重播驗 provenance。它可能**故意**是 extensional state revision DAG，不是 command/audit receipt log；若 state/keyframe 一致，兩不同 mode 同內容摘要合理，不是 hash collision（hash input 已合併）。
- [tests/test_v8.py](../../tests/test_v8.py) L70–85 已有語法/atomic reject、append 保留舊 object 與普通 diff；L88–125 既有 timeline replay/ownership tests；不重新跑歷史或冒稱新修正。AL-1.4 [§2, §9.2–9.3](../../docs/ARCHITECTURE_LOCK.md) 要求 EntityIdentity / provenance / 世界修訂／分支世界和事件物理因果分開。LC01 只釘住境界：如果將來私史／信任／具身資源需要生命週期或 operation lineage，要另外建立合法身份契約，而不是從目前同結果 patch 逆推。
- 三 Dot 靜態反審：技術方指出 same-plan-mode alias 真 code path；實作反方核 deterministic IDs、Runtime.last_plan 可區分當時 mode 但 dump 不保留、兩路徑 new/deep-copy 不證個體更替；科學／主控同意只驗 operation-intent distinguishability，不將命令模式直接當生命、授權或因果。我們查目前 cause 消費點，未見正式個體 consumer 已依 plan mode（非全域保證）。Gemini 獨立文字覆審實際退出0，反對把這視作 state DAG bug，也反對在 cause 加 mode 作直接修正（會改 event hash、dedup/replay/golden ID 及潛在消費端相容性）；主控採此意見，**不做 mode-tag candidate、新 event schema 或虛構真實 identity token**。未來可考慮獨立合法 operation provenance／有版本的 identity lineage，但此案未實作、未證必要、未准入。

## 唯一固定小型試件

全部離線、tick=0，四個獨立實際 Runtime 實例從 identical empty World（builtin registry）開始。傳入明確 `NoStep` backend（固定 research backend_id/options、任何 step 記 count 並 raise）和 `NoRender` renderer（任何 render 記 count 並 raise）；不用真 physics、render、native model、planner、emotion 或 body simulation。CPU Settings，object_budget=2、checkpoint_interval=5、max_ticks=1、region_size=10、memory device=cpu；已存在空 private assets directory，沒有 material map 或外部資產。所有操作只走原 `Runtime.apply_plan`，不手寫 patch、替換核心函式或注入 cause；每個 Runtime 首次以同一明示 seed `Plan(mode='replace', groups=[Group(kind='box',count=1,dynamic=False)])`，其它 Group fields 依已凍結原 default（independent、無 anchor、color .7/.5/.3、matte ceramic、unit scale）；實際應得一個 `g0-0`，共同 initial root/seed parent/tick0。選 box 非活體，只測操作契約。以下無隨機、無後設挑選：

| arm | seed 後實際 Runtime.apply_plan | 固定審查用途 |
|---|---|---|
| A | append，groups=[] | 合法保留值／no-change command；last_plan.mode append |
| B | replace，重用唯一同 box seed Plan | replace 重建出同值物件；last_plan.mode replace |
| C | append，groups=[]（新的 Runtime、同 parent/tick） | same-command same-parent reproducibility，非在不同 head 又做一次 |
| D | replace，groups=[]（顯式移除），再 replace 同 seed（顯式重建） | positive state-history control：remove 與 upsert 分兩事件，即使最後同 `g0-0` 同 world value，也應可辨歷史；仍非實體生死證據 |

四個 seed + A/B/C 各一 + D 兩＝9 次實際 plan commits，三臂 path各2、D path3；4 roots 為同設定獨立 Runtime instances，但 seed/root hash 預期相同，不作獨立世界／統計樣本。記 full command mode/group payload（全合成）、seed/post world canonical digest、實際 Event.data patch/parent/tick/cause/id、path、dump digest、last_plan.mode；另以 fresh 同 reference NoStep instances 對各真 `Timeline.dump()` 一次 `Timeline.load` tick0 replay，核事件及 state/cursor/hash，不能靠目前 Runtime.last_plan 逆推。整份原始合成 dump 可留作重現；沒有讀／寫使用者原世界或資料庫。NoStep/NoRender sentinel 全實例（含 load）計數必零，無實際 step/render/IPC/J2。此案只驗 tick0、單物件、無動作和攝影，非一般長世界 replay。

**強解析對照**：獨立 Python stdlib canonical UTF-8 JSON sort_keys、compact separators、allow_nan=False，以實際保存的四元組 parent,tick,patch,cause 重算 SHA256；全部9個事件 path occurrence 核一致（共同 seed 重複出現按全分母列）。不新增 command metadata、不把 plan-mode 提供給 event decoder，不比較 Python object identity 或不同操作生成的 hash 代表生死。

**事前判定**：
1. 真 seed roots/head/ticks/合法 worlds 同一，A/B/C/D 最終 world canonical 值／同 `g0-0` 相同；A/B/C 最後 event parent/tick/cause/empty patch 同，實際 event ID 與完整 serialized Timeline dump 同（C 重現 A），但 A/B 的 `last_plan.mode` 不同。此時裁決「已接受的不同 operation mode 在相同 state-revision key/dump 無法辨識」，不稱加密雜湊碰撞、真個體被重生或現存 replay 偽造。若實際 A/B 不同，保留反例、停止 alias 主張，不枚舉其他物件／規格或改 source。
2. D 途中 empty world、顯式 remove `g0-0` 與下一 event upsert 同名 ID、parent chain distinct；與 A/B/C 最終同值世界卻 event ID/dump 不同。此證原 DAG 可區分**已發生的 state transitions**；不無条件推導同名 label 等於同一個體復活。C 只證 deterministic invocation，不是授權重送原交易。
3. 四臂 replay loaded world/head/tick/events 與真當前資料一致、完整 event hash 對照皆過；NoStep/NoRender 絕對0。若任一 fixture／hash／replay／資源失敗，保留全分母、已完成、錯誤及未跑項，不重試。無模式候選、schema patch、hash/cause 修改，不重新保留當前 metadata 或 retest 舊 KP01。

## 環境、資源及停損

僅既有 project `.venv/bin/python`（既有虛擬環境 metadata Py3.12.2、system site enabled，Pydantic 2.14.4/core2.50.5，base NumPy2.1.3、Pillow11.1.0；已存在 user-local package directory 內 Torch2.7.1+cu126、psutil7.0.0，原件 metadata/版本檔已唯讀確認，**未 import／未執行 Runtime**）。用 pinned Python `-I -B`；明示加 repo root 作 exact source import，並 append 既有 read-only user package directory，只為原本 Runtime dependencies，核其版本／實際 module path，避免 -I 隱式少載入 user-site 導致舊環境失敗；不是安裝、搬移、下載或執行外部權重。Launcher `CUDA_VISIBLE_DEVICES=''`、OMP/OPENBLAS/MKL/NUMEXPR 單 thread 和 single CPU；第一個實際 Runtime import 屬唯一核准 run，若依賴缺失／版本不符，停止保留失敗，不安裝或換環境。研究本體 freeze 釘所用 repo sources hash（前後核）、同既有 Python／NumPy/Pydantic/Torch/Pillow/psutil versions。單 CPU、全 launcher 含 imports/replay **≤90s、8MiB scratch**（full synthetic event receipts、logs及資源測量；非 CPython RSS／OS guarantee），固定極小樣本，禁止額外 physical/render、網路／DB／VM/GPU、模型訓練或正式 source patch。先 push 預登，兩獨立反方＋主控核後才凍結程式，再明確只放行 exact freeze 一次。

即使 alias 如預期，只限定 characterisation 原 DAG 有沒有操作模式保存；沒有正式 consumer 為此受損或最小相容 identity 改善的證據，故**不得自行採納、改 cause/hash/生命週期語意或 project architecture**。不將此列為 First Mind／First Genesis 能力成功；所有 AL-1.4、I1–I5 正式、P1/J2、來源、環境與 HOLD 不變。

**事前 code freeze（無 Runtime import/run）。** 釘24個實際 Runtime/Plan/Timeline 及遞迴頂層 repo module sources SHA256（`probe.py:SOURCES`），實際 `sys.modules` 路徑集合及前後 hash 必完全符合、pinned interpreter prefix/版本及明示既有依賴版本／module origins 逐項核；任何環境 mismatch STOP，不裝依賴／重跑。CLI 單次明示 `CUDA_VISIBLE_DEVICES=''`、CPU threads1、原 `Runtime.apply_plan` 及原 `Timeline.load`（不呼叫 Runtime.load_data 或 Mujoco），Runtime 返回 world 對已提交 world 每次核、直接獨立 stdlib canonical SHA；no-op diff 精確七個欄位，並非 literal {}。9 commits/path occurrences／4 loads 與所有合成 dump、events、last_plan command、returns、explicit remove/recreate 控制同一結果收據（≤512KiB，未落實際使用者 worlds），NoStep/NoRender 任何呼叫都立即 fail，保留已得 attempts/結果。既有 launcher 單 CPU 86+2s whole timeout、`-I -B`、1MiB per-file 與 bounded records、8MiB aggregate measured apparent/allocated，rc/time/stdout/stderr/resources 保留，任一資源超限 failure。第一個 Runtime import 僅在 exact freeze 經兩獨立覆核及主控一次性 GO 後；無修復候選、mode tag、新 schema、外部資料／GPU/physics/render。

## 唯一啟動及停損 · 環境門預先拒絕，LC01 NOT EXECUTED／UNKNOWN

封版 `1734289dc25aefc33579a47ab195cc12b3f96b04`（probe SHA256 `74fd0ff1087eec582c7b21b0a7fadfbf39c980f159370f13f7591bac70e7b765`、launcher `852c192c69922f5e173c38b44fd136d12906f9754d8e2db913882f1ec944a59d`）經兩反方及主控先於執行覆核，一次性啟動。外層 rc1、stage=environment、AssertionError（原件空 message），**0/4 Runtime arms、0/9 實際 plan attempts/completions、0/9 path-event occurrences、0/4 load attempts/completions，0 step/render、0 verified dependencies，無任何假設結果或模型分數。** [原始 result.json](observed/result.json) 2,740B、SHA256 `c9d704713717251b51605f6440b9fad129cfda7b74ce76d4fb45b82a2f2b68e4`。外層牆鐘0.05s／inner0.03s，RSS15,512KiB，兩層 exit1；stdout/stderr 原件均0B；final filesystem apparent7,050B／allocated20,480B，8MiB/90s 未超限（[resource receipt](launcher/resources.json) SHA256 `66cdca47f0e4d10ecb5cc37f9b05264427f4a8f83f0fb40a1501e8762faa3841`）。

**失敗歸因，不再執行。** 主控要求停損；實作方僅對已保存的 pre-import source_hashes_before 與 freeze Python AST 的 SOURCES literal 靜態比對，並以 `git show fcbde66:<source>` 的 bytes SHA256 獨立核原件。24/24 saved source hashes 與公開 base **完全一致**；freeze 人工填入 `registry.py` SHA 漏抄七字元 `b1a7ca7`，其 literal 與真實 SHA 不合，其餘23條一致。實作方的轉錄錯誤，非 source drift 或依賴不可用；本輪 integrity gate 正確 fail closed，未達 Runtime import。具體兩個值及逐來源總數見 [靜態歸因](observed/static_attribution.json)，只是保存 receipt 的唯讀診斷，沒有 import、重跑、修補、替換封版、另建變體或降低 gate。未實際確認 Runtime dependencies 可用，亦不能推定其不可用。

**所有科學問題不判定。** 預登的 A/B/C same-mode／different-mode alias、D remove-recreate positive controls、event ID／world/dump/last_plan、tick0 replay 結果皆未知、未執行，不得以事前靜態可能性當成已測。不能宣告 accepted plan mode loss、缺陷、生命週期、修復採納或 I2／First Mind／Genesis 進度。即使前置失敗屬可定位工程錯誤，也依本案一回合停損，不藉換 hash 補考；保留全部計畫、失敗來源表與證據。只有真正不同的研究決策及另行授權方可開新題。AL-1.4、P1/J2、DB、VM、原始 source、main 與所有 HOLD 不變。**LC01 未到實驗階段即結案。**
