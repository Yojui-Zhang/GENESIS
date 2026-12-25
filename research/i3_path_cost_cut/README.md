# EA01 · I3 個體路徑成本代理與回饋切點

**預登／未執行。** Base `eeea2c0a1103755e7bb2732b8b5300d64aaec6ee`（已核公開 main，獨立 clean `dot/i3-path-cost-cut-01`，非管理/P1 分支）。依 AL-1.4 §0、§5.7、§9 個體狀態與時間/成本責任、I3/I4 的經驗發展/跨身體比較。只研究舊 Python 世界的實際使用端與同成本政策比較，非正式 Native cognition／能源／I3 驗收。非 I1 M05–K01、private history、VR/VG/ET、Query/LB/LC 或 wake-C01：該等不核此 agent distance/cut settlement。已查 `docs/COGNITION.md`、`docs/REQUIREMENTS.md`、PROJECT_PLAN、RESEARCH_HISTORY、公開世界驗證與 tests；舊 `tests/test_v8.py:128–133` 僅手設 energy=.05 後 rest、emotion 避讓，無相同軌跡改結算切點的比較；未發現原規格定義這個 scalar 是物理功、主動 locomotion 或規範每 outer-cut 弦長的精確語意。若它本來就是 outer 弦長代理則應明訂固定切點，不稱跨 backend 等量；本題檢驗另一可比較語意「已交付逐段位置的累積 polygonal path length」。

## 決策與具體程式證據

實際 `genesis_lite/runtime.py:23–30` 選 reference/articulated-v1 或 mujoco-v1；`autonomy.py:57–58` 的 `account` 以本段 XY 端點 chord `math.hypot(end[0]-start[0],end[1]-start[1])` 增 distance、能量扣 `travel*drain_per_meter`。`autonomy.py:33–55` 的 `decide` 依能量 <.1 rest、energy>0 才 move，並用 energy 改速度。`articulated.py:139–169` _body/decide每substep，積分接觸後每substep `account`；`mujoco_backend.py:80,90–109,118` 亦每substep decide，但整外tick才用初終端 account，沒有逐段結算。即使兩後端能得到**同一段合法位置序列**，回返弦長可消失，且即使同單調直線整段距離相同，下個 decide 時 energy 的可用時界不同。這是實際 caller 差異，不是感測/動作資料已送達、物理相同或模型學會。只用既有 account、decide、AgentState 的純函式實參；不啟動兩個 backend、Runtime、DB或IPC；不把原世界硬寫成此代理。

**前固定対照**（所有臂同一初態 mode=seek、waypoints=[(10,0,0)]、energy=.11、drain_per_meter=.02、default speed .5/interval .25/arrival，無 emotion、無 neighbors、同 next_decision=0、每臂全新個體；位置數列是在切點已知的合成記錄，not a solver trajectory）：

| 組（每組兩個配對執行，一次同時點 decide） | 每段結算的獨立 1D Fraction oracle | 全切結算的原結果期望 |
|---|---|---|
| stationary 0→0→0（t=1） | distance 0、energy 11/100、move | 同 |
| straight 0→1→2（t=1） | distance 2、energy 7/100、rest | 同 |
| return 0→1→0（t=1） | distance 2、energy 7/100、rest | distance 0、energy 11/100、move |
| shared first segment 0→1，在第二段之前 t=.5（每臂同一個唯一決策機會，不先呼叫其他 decide） | 逐段已結算 distance1、energy9/100、rest | 原 outer-cut 結算尚不可見，distance0、energy11/100、move |

所有路徑 z/y=0，兩段時間戳 0,.5,1，對照只變 account 切點而**不變決策時點或決策數**，每個 fresh agent 決策計數增1；不將同一切點當多獨立真樣本。總4配對/8函式臂，沒有隨機性、無訓練與參數調整。path oracle `sum(abs(Fraction(x[j+1])-Fraction(x[j])))`（不呼 account）；每cut oracle 同一終點或 t=.5 尚未到 outer close 則0，energy=max(0, 11/100 − distance*2/100)，按原 rest門 `energy<1/10` 判斷。比較 distance/energy abs error ≤1e−12、intent/decisions exact；stationary、straight 終點無差正控；return與prefix政策反例必須如表成立，否則不採『切點造成差』的裁決。列出實際 desired、決策時點、異常/缺行/未測；不以 endpoint 0 等同沒有位移或沒有成本。

**限制／反方**：xy polygonal path length 是取樣代理，不是未觀測連續曲線長、功/熱/焦耳，不分主動驅動/被動外力；兩者若位置序列一樣，`account` 完全同輸入；有阻擋主動出力但零位移的圖景亦可得到零代理。故不可藉修正後判斷實際代謝、能耗、因果學習、身體轉移或世界物理完全一致。要物理/認知成本另需可用的實際 actuator effort/work、合法自身感知來源與校準；本班不造假物理實驗。專案舊 backend v1 若正式調整結算語意必另版本化及主控遷移/對照結案，**不改既存 replay/digest/正式 source**，未來真跨 backend 對照須各自證真軌跡和時序。

**最小未啟用方案**：只存 review patch，把 MuJoCo `account` 從外tick末改為每 `mj_step` 後的同一 agent 身體位置增量，於下一 substep `decide` 前結算；移除舊末次重複扣，static parse/patch apply（只到臨時複製原 source）且不 import/backend run。另直接呼叫無模型依賴的原 `AgentState/account/decide` 測上述表，候選結算方式對照如何重用 account，而非假裝已經跑 MuJoCo。`genesis_lite/__init__.py` 與 `world/__init__.py` 空，`autonomy` 只 numpy/pydantic/純 schema（header `BaseModel` 等），不用 Runtime/torch/MuJoCo/DB；使用既有 .venv Python3.12、NumPy/Pydantic已安裝（只讀套件metadata），隔離 `-I -B`，顯式加入本研究 worktree，單核與 BLAS threads=1。預期 import 不帶 `sqlite3`/`torch`/`mujoco`/`genesis_lite.runtime`/backend；如不符停，不安裝／mock替代。只寫 research 目錄和獨立 tmp，1 CPU11（查idle），總90 s，tmp8 MiB（file size cap、記錄總量），最多三次只修工程錯且保完整失敗。未連結/運行 C++、禁止第二主機/GPU、J/作用/solver/封存資料/P0。任何預期不成立或要變物理契約才獲益則停止。回退 eeea2c0；研究候選未啟用，主控另裁，不直接進發佈。

## 結果（limited evidence，非實體能耗／學習）

預登 `d099eb0adb403c3d6308c80f0b5b3297d007f40c`、凍碼 `35b44e78e6c030d35bfa31a65225bc134fede696`。固定 [`ea01.py`](ea01.py) SHA256 `5f52ddcd7d00833e34f8c2607ab4c532badabd96da5b36092901d42ed7977337`、[未啟用評審diff](mujoco_substep_account.patch) `0d48eb809b1e5f6c71a3969d907298e610748b87e605961f741f4f84d6a09471`。原 source未修改，autonomy SHA `e812b38598af3483258b4b55b45f90333f7d6bb375e6176a1070815f09a2874d`、articulated `e569e8346cd6112d02fd89783e02e0ace79873418e5c37a10993631e1f015bfa`、mujoco `c6305e916f2d991982e94ec2df4da35788ea58925f41b2eeecb905ea8e3e8d8e`。唯一對照執行 exit0，4配對共8臂，實際每臂只一次 `decide`，固定決策時點一致、期望值/行數全相符，0修正。原[完整收據](EA01_RESULT.txt) SHA256 `a28c6c28f26ff9792124be17d45e56f46226b4f6c3ee046800b88181fe3b8f00`，[time](EA01_TIME.txt) `53ed2951fdc7edfaf6bfaa042cddd80dfee5975091b28bfcad51fcec1bf58c7f`，CPU11，wall0.22s、peak RSS43488KiB、tmp26791B。真後端只複製原 source、套 patch 及 `ast.parse`，未載入/啟動、沒有 SQLite、IPC、模型、GPU、physics solver、真身體或 world 寫入；`AgentState`/`account`/`decide` 原模組 `__file__` 比對正確、forbidden modules 不在 sys.modules。NumPy/Pydantic 既有環境；純計算無新權重、資料或依賴。

| 實際對照 | 原 MuJoCo outer-cut 代理距離、energy、intent | 同 Articulated 每段代理距離、energy、intent |
|---|---|---|
| stationary@1 | 0 / .11 / move | 0 / .11 / move |
| straight@1 | 2 / .07 / rest | 2 / .06999999999999999 / rest |
| return@1 | 0 / .11 / move | 2 / .06999999999999999 / rest |
| shared-prefix@0.5 before outer settlement | 0 / .11 / move | 1 / .09 / rest |

2/2同行為正控、2/2預告負例切換（不是統計樣本或提升分數）；8/8 距離/energy 與 Fraction oracle 的絕對誤差≤1e−12，intent/next_decision/decisions exact，直線兩臂非逐位相等，保留 binary64差；move 的 desired=[.2775,0,0]，rest=[0,0,0]；決策數各1，t1 next=1.25，prefix t.5 next=.75。不能稱某個體成功省能或更自主；舊 outer 費值不同不是優秀策略。return證明弦長不足，prefix證明即使最終直線同距離，**中間可用時間本身能改下個策略**。多一個結算不代表多一次決策/喚醒。因為路徑/觀測序列由試件提供，未聲稱真後端會生成這條軌跡、接觸/身體語意等量，未測含主動/被動/阻擋真 effort。

重現（從本隔離研究支、只有純函式）——原 `.venv` 有 editable `.pth` 指向不同 checkout，故額外 `-S` 禁 site 啟動，明示已安裝 venv/base site-packages，`-I -B` 且 fixture 插入並核本repo，**不導入任何舊 source 或未授權檔案**。不安裝依賴。不允把本命令替換成 MuJoCo、Articulated 或世界測試。

```bash
set -eu
dir=$(mktemp -d /tmp/genesis-ea01-XXXXXX)
mkdir -p "$dir/genesis_lite/world"
cp genesis_lite/world/mujoco_backend.py "$dir/genesis_lite/world/"
cp research/i3_path_cost_cut/mujoco_substep_account.patch "$dir/"
(cd "$dir"; git apply --check mujoco_substep_account.patch; git apply mujoco_substep_account.patch)
export TMPDIR="$dir" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
VENV=/home/6T_HDD/GENESIS_Model/.venv
BASE=/home/es912/miniconda3
(ulimit -f 8192; /usr/bin/time -f 'wall_s=%e peak_rss_KiB=%M exit=%x' timeout 90 taskset -c 11 \\
 "$VENV/bin/python" -I -B -S -c 'import sys,runpy; sys.path.extend([sys.argv[1],sys.argv[2]]); script=sys.argv[3];sys.argv=sys.argv[3:];runpy.run_path(script,run_name="__main__")' \\
 "$VENV/lib/python3.12/site-packages" "$BASE/lib/python3.12/site-packages" \\
 "$PWD/research/i3_path_cost_cut/ea01.py" "$dir/genesis_lite/world/mujoco_backend.py") >"$dir/raw.txt" 2>"$dir/time.txt"
```

**反審與裁決：收純結算對照及未啟用最小候選，HOLD 實際 backend/成本／自主能力。** 獨立 reviewer核原兩 caller、oracle、8臂/收據、patch 在實際 `mj_forward` 後存 scalar position tuple、每 `mj_step` 後對該 dynamic agent `account` 並更新 previous，撤除舊 outer account，沒有重計，不改 solver/control/physics state 公式；下一 due decision 可使用更新成本。probe只有 AST，未證真執行、實際 path parity、substep碰撞與能量、時延／resource或舊 runtime compatibility；若採用此片必另給 backend_id/設定及回放遷移版本，由主管審查，原 v1 不能同版靜默替換。現有 source 未動。明示 proxy 不分被動與主動、0位移不能推0 effort；需後續可信 actuator/本體量測才談真正成本，不靠擬定分數。回退 eeea2c0；本題固定對照完成，不擴同類路徑矩陣、無正式放行。條件證據可供主控比較 I3 時間結算邊界、I4跨身體/後端遷移必要前置。
