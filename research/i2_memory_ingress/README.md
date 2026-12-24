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
