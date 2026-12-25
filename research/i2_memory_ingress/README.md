# MB01 · I2/G5 私有記憶聲明容量是否在資料載入邊界成立

**預登／未執行。** Public main `eeea2c0a1103755e7bb2732b8b5300d64aaec6ee`，獨立 clean branch `dot/i2-memory-ingress-01`，不帶I3、I2 Event/Keyframe、P1分支或私有資料。依 AL-1.4 §0/§5.7/§9–10 有界具身個體經驗、私史/世界事實分開、版本化。只在舊 Python World schema 的**宣告 count cap**範圍研究，非 native 已部署認知、記憶/遺忘學習或 RAM/byte 容量門。既有 R5F_PROTOCOL②「只測這一條 append/FIFO 路徑，不推論任意載入狀態都有32上限」正留此未驗點；已查 R5F、Cognition、歷史與 tests，不重做 32字串、UTF8、封包/SQLite容量、M01-M04票差、EA01時間切點或I2 alias。

## 決策缺口及現有使用端

原 `genesis_lite/world/autonomy.py:21–30` `memory:list[str]` 與 `memory_budget >=1` 分別驗型，`validate_goal` 僅檢waypoints/index，不驗記憶實際count≤聲明；`genesis_lite/world/contracts.py:Object.agent:AgentState|None` 與 `World.model_validate` 確實為既有 raw World 公開資料狀態型別。`Runtime.load_data/edit`（runtime.py:149及80–85）先 `World.model_validate`，Runtime.validate 只管 object_budget/資產等；`Runtime.event:137` 和 near obstacle append (`autonomy.py:46`) 截尾，只保彼兩路，不保任意載入、重建或直接設定。具體合成raw `memory_budget=2,memory=["a","b","c"]` 即使沒有新事件也可聲稱cap2但保有3筆本人記憶；若原AgentState/World真接受，則資料入口不能以該宣告充當有界認知證據，任意世界狀態上的「遺忘/容量」結果會失去前提。非實測某實際舊檔違規，不讀檔/載入正式世界。

最小候選只提供原 `AgentState.validate_goal` 中 `len(self.memory)>self.memory_budget` 明確拒絕（不自動截尾/回填/改寫/永久刪私史），不改 memory_budget 自有型別/上限/真容量格式、事件、模型/solver、World 欄位或正式source。對合法已授權資料選的**聲明 cap 提升**不拒，不證使用者權限或動態資源分配。已超限舊檔不得自行簡化後載入；若採用須由主控另版化/處理舊schema合法性與拒絕。只檢查一次 raw 資料界線，非每時間點記憶保障；Pydantic after-validation 的賦值錯可能已改原物件、list in-place 不必經validator，另保留兩個明確殘餘反例而不擴全state framework。`Runtime`、Timeline、SQLite、真模型不 import/run，不宣稱 live/原子提交/重播/ACL 或真正容量防護，任意文字仍非固定 bytes，未驗 OS/VRAM/全生命週期。

## 六個固定家族 × 兩臂（預期先定；純資料，不是模型獨立樣本）

每個 family 新物件，固定 agent A，raw World 定義 `body`+原Part，`dynamic=False`，另被動 B `agent=None`。兩臂同raw data，同 origin modules，候選僅 scratch 中上述一條 invariant。分別真正呼叫原 `AgentState.model_validate` 與 `World.model_validate(raw nested)`，比較完整 model_dump 簽名（sorted JSON canonical SHA256、同 agent memory/count/budget、B被動欄保留）。不觸碰世界DB／backend／history；不把模型物件本身等同 raw revalidate。

| case | 已固定輸入/操作 | baseline 與候選預期 |
|---|---|---|
| P0 below | budget2，memory=[a]；AgentState/raw nested World | 兩臂均接受，原值不改、hash相同、B無AgentState |
| P1 equal | budget2，memory=[a,b]；同上 | 同上等界，原 string/order 不變 |
| N1 over | budget2，memory=[a,b,c]；直接raw AgentState/World nested | 舊接受3>2，新以 validation count理由拒二入口；不改raw來源、不偷截尾 |
| P2 authorized enlarge | fresh legal budget2 len2，可信輸入先把cap合法增3，再memory=[a,b,c]，完整raw World重新驗 | 兩臂接受保留3筆、hash相同；不是任意peer有權提cap |
| R1 mutable nested list | fresh legal World cap2 len2，直接 `w.objects[0].agent.memory.append('c')`（故意繞field setter），原live仍3；序列化 model_dump 再以原 World.model_validate | 兩臂直接append皆仍可超限（不宣稱不可變live memory）；舊raw重驗接受，新raw重驗拒；live未自動修復、raw未截尾 |
| R2 invalid budget shrink | fresh legal AgentState cap3 len3，賦值 `memory_budget=2`，捕捉ValidationError及**賦後真object**cap/count，raw model_dump 再驗AgentState與World | 舊setter接受，raw仍接受；新setter須因over-cap拒，但可能原物件已成2/3 dirty（記實際；若已rollback仍3/3要正確接受raw，若2/3必拒raw）。不由例外推原物件原子回退；不自動修/切舊歷史。 |

P0/P1/P2 跨兩臂 canonical 完整輸出一致。N1、R1、R2逐項區分拒／接受／dirty；合法正例必保留所有條目，不得暗改 count、資料、排序或新建提案。原版超額是否 accepted 也作可否證（若原版拒便沒有此缺口，不調預期）。任何 data/patch/import/退出/預期或資源不符即保存負結果停，不擴矩陣。**12 arm-cases（六 family 的兩臂）+輸入內嵌驗證，不是12過去經驗或真 actor。** 只對有效 raw ingress 邊界限定判斷，不允改正式 schema/舊世界格式或進 I2/G5驗收。

## 資源與實際方法（預先鎖定）

單CPU11（開始再核idle）、一次總 timeout90s/臨時與輸出≤8MiB。固定真 base 7個純schema source (`genesis_lite/{__init__,schema}.py`, `genesis_lite/world/{__init__,autonomy,contracts,mesh,sdf}.py`) 的原樣副本至新scratch candidate，只套未啟 patch，兩程序**序列**執行相同 fixture（base實際研究worktree/candidate臨時包），無程序互傳世界資料、無DB/IPC或solver；只用 synthetic dict，前述 source import 靜態已核僅schema/numpy/pydantic/stdlib，mesh/sdf函式不執行。既有 Python3.12 `.venv`，`-I -B -S` 禁 editable `.pth`，顯式已安裝 pydantic/numpy site dirs、本次root，驗 `AgentState`/`World` module path及禁入 `sqlite3`/MuJoCo/torch/Runtime/physics/Timeline` 等。依賴不相容停止，不安裝、mock或改驗收資料。如有最小 harness 工程錯≤3修，保留凍碼/失敗，僅純fixture修；不改原架構/正式main、不運行舊封存資料或訓練。兩臂raw JSON、stderr/time、positive hashes cross-check保存；回退 `eeea2c0`。

## MB01 結果 · raw ingress 限定收件

預登 `814a9502a976d4260bbae40499861497e6a2340d`，凍碼 `df89a39c9735966ef188445bf55f161d14d02850`，原 [probe](mb01.py) SHA256 `706766de64b0b75c857e84c5d75faaf8a1b9b5eb4adbac64bc53ee8a0e39b750`，[review-only 一行 patch](declared_memory_count.patch) `289d5b85ed9b181b44d37051e3108408f8b79a7478a79759eb2bf7c082f9b4e8`。原 `autonomy.py` `e812b38598af3483258b4b55b45f90333f7d6bb375e6176a1070815f09a2874d`，scratch候選原件 `e7952bf3f3057886ca5a6eb3a56f96a7dde6f381c3880794b9d8097c532ebdf1`；兩臂原 `contracts.py` `bdb992a201e57173e9d9027c1a3f1cfecc9f522f02812a0430a9f4063002c8b3` 相同。**只一次整組純執行 exit0**（兩個本機序列Python source process + 純JSON正控比對，無IPC情境或世界），0.51s、peak RSS44004KiB、tmp44105 bytes，0工程修正。Python3.12.2／NumPy2.1.3／Pydantic2.14.4，forbidden runtime/DB/solver等依賴未載；0 SQLite/IPC/physics/模型、0舊世界、0訓練/J。原 receipts：

- [baseline](receipt/baseline.json) SHA256 `fd9d4a903cbb92138342eec38884c1cb7e10aa5ad843d251f6351c5fd42a6486`
- [candidate](receipt/candidate.json) `50732d658fec2d38d0cfd29d30aea4d80891c0887a7f8d229afa2a871e58afef`
- [cross compare](receipt/compare.json) `93481c17db054ad8a0943fb9a742149787c2e96555722139c2ea4c75399f56bc`
- [time/stderr](receipt/stderr_time.txt) `5df392db1a4320801c5ad831419e12faa95a99cb413a1d90e224da7ad39d9d2b`（單行正常計時 `wall_s=0.51 peak_rss_KiB=44004 exit=0`），[other stdout](receipt/stdout.txt) 空 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。

| 固定家族 | 舊實際結果 | 一行候選實際結果 |
|---|---|---|
| P0 raw below | AgentState及World接 budget2/count1 | 同，完整hash同 |
| P1 raw equal | 兩入口接 budget2/count2 | 同，完整hash同 |
| N1 raw over | 兩入口接受 budget2/count3 | 兩入口明確 `declared_count_error=true` 拒（World loc objects/0/agent） |
| P2 可信fixture增聲明 cap | 先budget2→3、memory3；原World重新驗接受 | 同，完整hash同，不證呼叫者有實際ACL |
| R1 原live nested append | live仍budget2/count3；raw reingress接受 | **live仍budget2/count3**；raw World reingress拒，原live不自動回復 |
| R2 invalid shrink | 3→2、count3，setter正常、dirty，raw AgentState與World接受 | **setter的確拋ValidationError，但原物件已budget2/count3（dirty）**；兩raw重新驗皆拒。不是賦值原子或錯後自動rollback。 |

3/3正常家族全序列化hash跨臂一致（包含非agent B，保原順序）、N1兩個原入口實際越界接受/新拒；R1/R2是實際 Python live state殘餘反例，非假設罷免。六家族兩臂12 arm-cases，無模型或獨立環境分母。所有 raw 輸入資料在函式前後 canonical相同，不藉修改輸入、截斷私史或改 cap製造通過。這個新證據補 R5F已明列的任意 raw載入缺口，不重驗32 FIFO/bytes/歷史；沒有讀任何已存在世界/封存檔，未測實際Runtime錯後交付狀態或資料庫 replay。

**重現**（純 schema，不連結或啟動任何 engine）。`-I -B -S` 避免 editable `.pth` 指向別的主控worktree，手動加入既有venv/base site-packages，fixture核實 source module path及禁載模組。只複製原schema七檔、scratch套patch、順序純兩 process 與JSON交叉比對。CPU11（核idle）90s／tmp8MiB，沿本次完整命令，沒有runtime／SQLite／IPC：

```bash
set -eu
dir=$(mktemp -d /tmp/genesis-mb01-XXXXXX)
mkdir "$dir/candidate"
git archive eeea2c0 genesis_lite/__init__.py genesis_lite/schema.py \\
 genesis_lite/world/__init__.py genesis_lite/world/autonomy.py genesis_lite/world/contracts.py \\
 genesis_lite/world/mesh.py genesis_lite/world/sdf.py | tar -xf - -C "$dir/candidate"
cp research/i2_memory_ingress/declared_memory_count.patch "$dir/"
(cd "$dir/candidate"; git apply --check ../declared_memory_count.patch; git apply ../declared_memory_count.patch)
export TMPDIR="$dir" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export VENV=/home/6T_HDD/GENESIS_Model/.venv BASE=/home/es912/miniconda3 ROOT="$PWD" SCRIPT="$PWD/research/i2_memory_ingress/mb01.py"
(ulimit -f 8192; /usr/bin/time -f 'wall_s=%e peak_rss_KiB=%M exit=%x' timeout 90 taskset -c 11 bash -ec '
 run(){ "$VENV/bin/python" -I -B -S -c '\''import sys,runpy;sys.path.extend([sys.argv[1],sys.argv[2]]);script=sys.argv[3];sys.argv=sys.argv[3:];runpy.run_path(script,run_name="__main__")'\'' "$VENV/lib/python3.12/site-packages" "$BASE/lib/python3.12/site-packages" "$SCRIPT" "$@"; }
 run baseline "$ROOT" >"$TMPDIR/baseline.json"
 run candidate "$TMPDIR/candidate" >"$TMPDIR/candidate.json"
 run compare "$TMPDIR/baseline.json" "$TMPDIR/candidate.json" >"$TMPDIR/compare.json"
') >"$dir/stdout.txt" 2>"$dir/stderr_time.txt"
```

**裁決與退出**：只支持原始 dict / `model_dump` raw資料入口的聲明 count invariant；不宣稱所有 `model_validate(existing model)`（instance reload可能受 revalidate_instances semantics）或賦值、列表變更的live保障。模型 after-validator 可能在錯後留下invalid狀態，不能拿ValidationError自證 rollback，R2明確反例；原有Runtime複本/事件交易的實際安全性未測，不能藉此估計dirty live或重播成功。若主控選此候選，必另有完整raw revalidation真入口與拒絕原始非法狀態的版本決策，不自行處理舊 archive；不截尾或刪除記憶、不假設真正角色ACL增cap、不可拿 count 當byte/OS/RAM/長期歷史上限。無新權限/歷史讀或學習證據。獨立反審核此限定入口與殘餘反例，既有正式 source完全不動，僅研究 patch；HOLD正式runtime、I2/G5/M1/M2。回退 `eeea2c0`。此具體假設結案，不添 setter framework 或再生成同構測件。
