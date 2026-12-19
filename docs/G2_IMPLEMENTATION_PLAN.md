# G2 自主生成與迭代精修實施手冊

> 唯一現行架構與路線見 [AL-1.1](ARCHITECTURE_LOCK.md)。下文衝突處已棄用（Deprecated），只供歷史追溯。

最新格式 4 的重訓數據與限制見 [多輪精修對照](G2_MULTIPASS.md)。

[總計畫](../PROJECT_PLAN.md) · [架構草案](ARCHITECTURE_PLAN.md) · [歷史報告](G2_QUALITY_v0.10.1.md)

2026-12-15｜父程式 v0.10.1｜規格 MAB-1.1｜建議工作組 W0–W6｜M1/M2、G2、R02–R05、R09–R15

**首批只做 W0、W1。** 目的是判斷第二輪停止的原因，分清提案、排序、表示與量測的責任。W2 起依結果選擇路線。維持現有 CLI、權重、世界、語意、材質、物理與情緒接口。以下未特別標為現有功能的欄位、測試與產物都是規劃。

## 1. 重新讀取歷史結果

本次以 Python 標準庫核對 [expected_eval.json](results_v0.10.1/expected_eval.json)、[expected_training.json](results_v0.10.1/expected_training.json) 及程式。依[該次品質報告](G2_QUALITY_v0.10.1.md)，歷史報表中的 `method=ranked` 對應 ExpectedFieldRefiner。獨立 pairwise 模型的[訓練紀錄](results_v0.10.1/pairwise_incomplete.log)中斷，不能共用此成績。

| 事實 | 對下一工作的影響 |
|---|---|
| 140 列含 20 初始及兩種方法各 3 種預算 × 20 配對。每種預算為 10 資產 × 2 seeds | [demo_data](../genesis_lite/gre/data.py) 每家族只有一句 prompt。每預算 5 prompts × 2 seeds，僅 10 種輸入組合，4 輪預算也僅 10 種不同 history。相同輸入評了不同真值。結果沒有逐筆 field hash，不能據此斷言網格逐位相同 |
| Expected Field 平均 IoU 0.465720 → 0.644256，F-score 0.707610 → 0.829986，Chamfer 0.085400 → 0.063855 | E1 同家族合成診斷。新舊方案同時改了容量、提案與監督，無法把收益全部歸給 critic |
| 1、4、8 輪預算的每筆 IoU、F-score、Chamfer 及 utility 相同。4 輪組全數第一輪接受、第二輪拒絕 | 第二輪最大預測增益約 0.010895，低於 validation 選出的 0.015。現有結果沒存被拒候選的真實表面分數，無法推論放寬門檻有益 |
| 4 輪組有 18 個 utility 改善超過 .005、1 個中性、1 個損害。表面 F-score 卻有 3 筆下降 | 下表列為已知回歸例。禁止拿這些列調參後再報獨立測試。utility 保留作推理排序，品質驗收另測 |
| [detail_eval](results_v0.10.1/detail_eval.json) 為 10 個 64³ 目標降採樣到 24³ 再重建。歷史 F-score 約 .5961 → .5993 | 此處容差 .025，生成評測用 .10，不能直接相減。生成粗場的實際誤差需另測 |

| 資產，seed 均為 42 | ΔIoU | ΔF-score | Δutility |
|---|---:|---:|---:|
| shape_00022，vase | +.00556 | −.17688 | −.01201 |
| shape_00047，vase | +.02918 | −.09370 | +.00268 |
| shape_00048，creature | +.17587 | −.02536 | +.11181 |

### 不載入模型的紀錄檢查

在專案根目錄用 Bash 執行。此段只讀取歷史報告。

```bash
python3 -B - <<'PY'
import json
from pathlib import Path
root = Path("docs/results_v0.10.1")
report = json.loads((root / "expected_eval.json").read_text())
train = json.loads((root / "expected_training.json").read_text())
assert train["manifest_sha256"] == report["dataset_sha256"]
def group(k):
    rows = [r for r in report["rows"] if r["method"] == "ranked" and r["iterations"] == k]
    index = {(r["id"], r["seed"]): r for r in rows}
    assert len(index) == len(rows) == 20
    return index
a, b, c = map(group, (1, 4, 8))
assert a.keys() == b.keys() == c.keys()
keys = ("occupancy_iou", "surface_fscore", "chamfer_l1", "true_utility")
assert all(a[i][k] == b[i][k] == c[i][k] for i in b for k in keys)
assert len({json.dumps(r["history"], sort_keys=True) for r in b.values()}) == 10
gains = []
for i, r in b.items():
    first, second = r["history"][1:]
    assert first["accepted"] and not second["accepted"]
    gains.append(max(v["utility"] for v in second["candidates"] if "utility" in v) - first["utility"])
    if r["fscore_gain"] < 0:
        print(i, r["fscore_gain"], r["utility_gain"])
print("max predicted gain, margin", max(gains), train["margin"])
PY
```

## 2. W0｜重建可比較基線

**範圍**為環境、資料及測試，不改方法。[歷史測試](TEST_RESULTS_v0.10.1.txt) 是 77 passed、3 skipped。當前預設 Python 缺 pytest 等依賴。以下為後續實施用的現有 CLI 命令，本次未安裝或訓練。建議先選定 CPU 或 CUDA 的 PyTorch 環境，再於隔離環境安裝專案。每次建立全新輸出目錄，保存完整標準輸出、錯誤與退出碼。

```bash
set -euo pipefail
python -m pip install -e ".[test,geometry]"
mkdir -p workspace
run=$(mktemp -d workspace/g2-baseline-XXXXXXXX)
echo "$run"
python -VV > "$run/python.txt"
python -m pip freeze > "$run/packages.txt"
python -m genesis_lite info | tee "$run/info.txt"
python -m pytest -q -rs | tee "$run/tests.txt"
python -m genesis_lite geometry demo-data --data "$run/data" --count 100 --resolution 24 --seed 300
python -m genesis_lite geometry train --data "$run/data" --out "$run/base.pt" --resolution 24 --channels 16 --latent 8 --conditioning spatial_anchor --codec-epochs 35 --flow-epochs 60 --batch 8 --lr 0.001 --seed 42
python -m genesis_lite geometry train-refiner --checkpoint "$run/base.pt" --data "$run/data" --out "$run/legacy.pt" --epochs 20 --batch 8 --pairs 2 --seed 90210
python -m genesis_lite geometry train-expected --checkpoint "$run/base.pt" --data "$run/data" --out "$run/expected.pt" --epochs 20 --batch 8 --seed 90210
python -m genesis_lite geometry benchmark-ranked --checkpoint "$run/base.pt" --expected "$run/expected.pt" --legacy "$run/legacy.pt" --data "$run/data" --out "$run/replay.json" --steps 32 --iterations 1 4 8 --seeds 42 43 --limit 10
sha256sum "$run"/*.pt "$run/data/manifest.jsonl" "$run/replay.json" > "$run/hashes.txt"
```

有已驗證的原始權重與資料時可直接使用匹配的檔案，省略建立與訓練，另建新報告路徑。原 base hash 見 [expected_training](results_v0.10.1/expected_training.json)。先比 manifest、模型配置、seed、裝置、dtype、訓練紀錄與評分方法。相同配置重訓若 hash 不同，只能列作重訓對照。

**矩陣命令**沿用上一段的 run 目錄，每個 steps 各呼叫一次。現有 benchmark-ranked 會自動列 initial，iterations 只接受正整數。下列為完整合成集的回歸，正式 E2 另鎖資料集。

```bash
for steps in 4 8 16 32 64; do
  python -m genesis_lite geometry benchmark-ranked --checkpoint "$run/base.pt" --expected "$run/expected.pt" --legacy "$run/legacy.pt" --data "$run/data" --out "$run/steps-$steps.json" --steps "$steps" --iterations 1 4 8 --seeds 42 43
done
```

停止條件包括資料或權重錯配、重大未解回歸、預算不可行。可繼續用小型 fixture 做 E0，但須列出 E1 缺口。外部後端缺失獨立列 skip，無須用它阻擋純 CPU 幾何診斷。

## 3. W1｜找出第二輪停止的原因

[expected.py](../genesis_lite/gre/expected.py) 以文字預測目標場，從目前場沿同一差值方向走 .25、.5、1 三種比例，另有獨立參數的 critic prior。兩者共用訓練來源。[ranking.ranked_refine](../genesis_lite/gre/ranking.py) 在任一輪無勝者時即停止，history 的 iteration 0 是初始狀態。單憑接受率無法識別缺陷。

| 工作項 | 建議修改位置與順序 | 完成判斷 |
|---|---|---|
| W1a 先寫測試 | 沿用 [test_gre_v101](../tests/test_gre_v101.py)，新增純評估測試。用固定候選測全拒、微小增益、並列、全部鎖定及拓撲失敗 | 初值不算接受次數。history、輸入陣列與既有輸出保持相容 |
| W1b 記錄候選 | 在 ranking.py 的候選與決策邊界新增可選 recorder。記錄每個候選的 round、父 hash、輸出 hash、步幅、分項預測、鎖區、拓撲、拒絕原因和耗時 | 關閉等價於原版。開啟不改亂數與結果。重複候選、非法、無增益、預算停止可區分 |
| W1c 隔離真值 | 在 [evaluation_v11.py](../genesis_lite/gre/evaluation_v11.py) 分離推理和評分。推理只收 prompt、起始場、合法條件及預算。封存決策後由離線程序讀取候選及真值 | 換掉測試真值後推理 trace 不變。被拒的合法候選也能評分，非法者列原因。任何離線最佳值不回流推理 |
| W1d 補報告 | [gre/cli.py](../genesis_lite/gre/cli.py) 僅負責選項與輸出。新增實際方法 ID、schema_version、checkpoint hash、steps、seed、輸入與資產分組，以及停止原因 | 新讀取器可讀舊報告，缺資料記 unknown。相同路徑拒絕覆寫，部分工作中斷可辨識 |
| W1e 分段成本 | [現有計時](../genesis_lite/gre/evaluation_v11.py) 的 seconds 包含 measured 評分。分離生成、提案、拓撲、評分器、離線評估與 I/O，GPU 計時處理同步 | 分別報實際嘗試輪數、接受輪數、終止原因與成本。稽核儲存成本不混入部署延遲 |

**保存策略。** 診斷模式下按內容 hash 暫存合法候選，逐例分片並限制總量。滿額就明示不完整，禁止把缺失當全拒。成本估算先用每場 `nx × ny × nz × dtype_bytes`，另計網格、activation、優化器、工作緩衝和並發。驗收報告附實測峰值。一般推理只留必要 trace 與最佳版本。

**先導資料。** 先在 validation 用同一個已知目標製造兩個相隔的局部缺陷，例如壺口凹陷及把手缺口，另鎖底座。同步測無缺陷、單缺陷、雙缺陷和鎖區內不可修四組，分開量測各區誤差。比較一次全域修正、兩次局部修正及同成本的多候選單輪修正。這能區分迭代本身的收益與多算幾個候選的收益。歷史共用 prompt 的配對只重現停止行為，不能單獨判定哪個壺型符合文字意圖。

**檢查是否只學到家族平均形狀。** [文字特徵](../genesis_lite/gre/model.py) 目前以詞和三字元片段雜湊編碼。另做四組對照，分別為訓練集同家族代表形狀、只輸出提案網路預測場、只跑 base、base 加精修。代表形狀使用已知家族標籤，單列為診斷。固定 seed 改一項描述，例如長把手改短把手，再固定描述換 seed。若精修提升平均重疊卻消除合法的形狀差異或忽略指令，優先改善條件資料、身分保持與局部約束。以部位尺寸遵循率、非指定區漂移、有效樣本間的幾何距離分別驗證，避免把雜訊當多樣性。

**診斷算法。** 限有配對真值的任務。對同一父場，把不修改也列入合法集合。逐指標計算「集合內最佳值減父值」和「集合內最佳值減實選值」，距離類轉成越大越好的負距離。前者量提案空間，後者量排序損失。各指標的最佳候選可能不同，另報同時滿足保護條件的候選比例。只比較實際走到的父場，不能把單輪離線最佳累加成未走過的軌跡。

| 觀察結果 | 下一個實驗 | 保留與回退 |
|---|---|---|
| 合法候選普遍沒有真實增益 | W3，改成依目前缺陷與部位產生不同方向的候選 | 保留原 critic，先不降低 margin |
| 有可改善候選卻被拒或排錯 | W4，固定同一候選庫比較校準、排序與獨立視角 | 先不放大生成器，沿用原提案 |
| 提案在體素化後已丟掉薄壁、孔洞 | W2 的表示往返及 W5 的局部高解析度或網格路徑 | 保留原網格作參考，無法表示的樣本計入覆蓋缺口 |
| 同一場重複取樣的差異接近宣稱收益 | W2，增加取樣或改用點到表面距離，另開協議版本 | 舊分數繼續保留，不跨協議宣稱提升 |
| 一輪已達目標，多輪無額外收益 | 保留早停，換多部位、多尺度與不同難度的挑戰 | 不強迫接受第二輪，多輪能力維持 UNVERIFIED |

## 4. W2｜資料與評估先分流

### 資料形成順序

1. **登錄原件。** 自有或已授權的掃描與人工網格優先，教師輸出另列。每筆留原始 hash、來源 ID、作者／來源群、用途證據、版本與日期、實際單位、軸向、家族、拓撲與部位標註。未知單位標 unknown。人工建模資產與實物量測分列。
2. **先分群再切分。** 原件、衍生圖、同源教師結果、退化對、近重複組放同一 split。用正規化表面距離或多視角相似度篩選疑似重複，人工覆核邊界。分列同家族新個體、整家族保留、未見拓撲與不同來源。切分後才產生增強資料。現有 [ShapeRecord](../genesis_lite/gre/data.py) 已查完全相同 field hash，擴充欄位先放旁附清單。
3. **測表示損失。** 原件 → 正規化 → 體素化 → 抽網格 → 逆變換，測薄壁、孔洞、尺度與法線。再加入 codec 重建，最後加入生成與精修。每次只增加一項誤差來源。現有 [import-obj](../genesis_lite/gre/importer.py) 要求閉合網格，開放曲面進另一條研究路徑，禁止靜默封口。登記匯入拒絕及分母。
4. **建立可控缺陷。** 從訓練原件製造局部缺件、填孔、比例扭曲、平滑、接縫與薄壁缺失，保留區域和操作。另取真實生成錯誤，避免只會還原自建噪聲。來源標示 synthetic degradation 或 model rollout。沒有教師中間步就只使用獲准的最終輸出。
5. **鎖定新測試。** 小型先導集估計變異、最低有意義改善、每組樣本與評審數。將測試協議、切分 hash、主指標、容忍界限與停止規則定版後再開封。既有 v0.10.1 測試已檢視，只作回歸。

### 教師與資料框架選擇

以下為 2026-12-15 規劃時核對的候選。正式取用前另鎖定 revision、來源條款、模型輸入、依賴及目標用途。本次沒有下載或使用其權重與資產。

| 候選 | 建議用途與邊界 |
|---|---|
| 自有掃描或授權網格、[Objaverse 資料卡](https://huggingface.co/datasets/allenai/objaverse) | 優先做原件往返、配對修正與未見拓撲。Objaverse 整體資料庫與個別物件的授權分開核對。先審來源，再做 GLB 到幾何輸入的轉換與損失紀錄 |
| [Microsoft TRELLIS.2](https://github.com/microsoft/TRELLIS.2) | 作影像條件 3D 與稀疏表示的外部候選。上游環境說明為 Linux、至少 24 GB NVIDIA GPU，屬該教師的環境估算。獨立環境、成本另計。權重、相依套件、輸入與用途通過查核後才考慮離線教師資料 |
| [Hunyuan3D 2.1 授權 §1、§5(b)](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE) | 條款限制用其作品或輸出改善其他模型，另有特定例外。規劃預設排除於 GENESIS 訓練、蒸餾、調參及選模資料之外。若另有明確適用授權再評估。不得將它當作無條件可用的教師 |

無外部教師時，以已獲准的原始資產及可控退化做獨立監督，保留教師比較缺口。影像條件模型不能取得額外視角後與純文字輸入混成同一排名。

### 評測任務與對照組

| 任務 | 推理可見內容 | 對照與分項 |
|---|---|---|
| T1 開放文字造型 | prompt、要求、seed。無真值深度 | 相同條件比較原生成器、單輪、多輪、同成本多次生成。依語意、指定部位、結構、灰模盲測與跨 seed 多樣性評估。多個合理答案不強求唯一表面 |
| T2 配對局部修正 | 有缺陷的粗場、文字、允許編輯區。已知缺陷 mask 和自動定位分組 | 不修改、單純平滑／細分、Expected、局部修正。測 F-score、Chamfer、法線、缺件、孔洞、鎖定與未編輯區漂移 |
| T3 參考條件重建 | 同一組對齊深度，或另組固定 RGB 條件。測試鏡頭保密 | 深度組比 [depth hull](../genesis_lite/gre/observe.py) 與修正。輸入軸和保留軸分列，增加斜視角。RGB 組須新建可比較入口，記相機條件與推斷處 |
| T4 跨尺度細節 | 一組由真值降採樣，一組為實際生成粗場，切開報告 | 三線性、純細分、[ContinuousDetail](../genesis_lite/gre/continuous.py)、局部高解析度。測共同點值、接縫、曲率、法線、近景輪廓與記憶體 |
| T5 可用資產 | 固定世界、尺度與註冊條件 | 新增規則前後模型雜湊不變。靜態觀測、碰撞、骨架分別驗證。動態要求缺依賴時明示拒絕 |

## 5. W3–W6｜依證據決定的實作方式

| 工作組與假設 | 最小實驗及程式落點 | 否證、代價與回退 |
|---|---|---|
| W3／IDEA-G2-01，R02、R11。重新定位殘存缺陷能改善第二輪 | 先沿用 [CandidateRefiner](../genesis_lite/gre/ranking.py) 對照。在獨立提案模組讀當前場、文字、尺度、局部幾何和允許的觀測。預測缺陷機率及區域殘差。先改粗比例，再對最有把握的區域生成多種方向。每輪重新觀測 | 比較真值區域提示、自動定位、全域更新與無定位。自動定位失敗先改監督。若連已知區域也失敗，查表示或提案。額外觀測需計成本，回退至單輪 Expected |
| W4／IDEA-G2-02，R02、R15。分項風險可減少誤接受 | 在同一候選庫先比既有 utility、保守分項門檻、成對增益預測。校準只用 validation。純文字可看自己生成的灰模多視角與語意約束，參考組才可用外來深度。對高不確定性允許保留父場 | 同容量、同提案、同訓練預算，報誤接受、漏接受、校準與全拒率。若表面退步未減或只靠全拒改善，保留原排序。未完成的 pairwise 分支須獨立重訓和命名 |
| W5／IDEA-G2-03，R02、R04、R05、R12。新增部位與薄結構需要不同表示 | 先用有把手與無把手、通孔與堵孔配對。比較密集 SDF、近表面稀疏區塊加可新增區塊、網格局部操作。將新增／刪除、接合與重算對應分成可拒絕的操作。每個候選檢查連通性、穿插與必要孔洞 | 僅在舊表面附近取樣可能無法長出遠離表面的部位，需額外空間提案。若接縫、運算或拓撲惡化，回已驗證表示。開放曲面採不同合法性檢查 |
| W6／IDEA-G2-04，R01、R03、R08、R10。可用性驗證能隔離壞資產 | [gre/integration.py](../genesis_lite/gre/integration.py) 僅輸出候選與能力，依 [架構 ADR-P01–P03](ARCHITECTURE_PLAN.md) 在副本編譯、檢查版本，再一次提交。先手工情境 B，再以 W3–W5 合格產物重跑 | 測未知 kind、衝突、支撐不足、同物件兩視角、舊分支回放、損壞資產及取消。任何錯寫停止整合，維持獨立匯出 |

**局部修正的最小訓練流程。** 以 train 原件和退化場成對取樣。先訓練缺陷定位，分別測區域召回與誤報。再以遮罩內近表面距離、佔據、梯度方向和邊界接縫作可消融損失，權重用 validation 選定。用前一輪實際輸出再構造下一輪訓練輸入。訓練 critic 時保留未參與提案擬合的訓練子群或交叉產生候選，減少只記住訓練樣本。最後才比較共同微調與獨立模型。

**推理決策。** 每輪從最後合格版本出發。建立候選，將鎖定體素還原到最初值，再檢查抽取表面和跨尺度邊界。硬條件不過即淘汰，合格者才比較預測收益與風險。達標、無有效候選、收益不足、取消、超時與資源不足分開回報。可保留最後合格版本作診斷，必要需求未達時不得聲稱成功。成本控制獨立記錄 geometry_steps、refinement_iterations、appearance_steps 及渲染 SPP。

## 6. 預註冊、升級與交接

**建議主試驗。** T2 在未見來源與拓撲上，固定 base、提案與評分權重、seed、初始場、輸入條件、解析度及取樣，主要比較 32 生成步下 4 輪上限相對 1 輪的逐例 F-score 差。0、8 輪及 4/8/16/64 生成步為次要矩陣，另作同牆鐘成本比較。完整呈現每格及失敗，禁止選最佳格事後改主試驗。T1、T3、T4、T5 分別驗收。

- **量測可靠度。** [現行 metrics](../genesis_lite/gre/evaluation.py) 按面積各取 2,048 點，兩面使用不同亂數種子。先對同網格自比，估計採樣誤差及容差敏感性。歷史欄位 chamfer_l1 為雙向最近點距離均值再取平均，明列距離定義和單位。體素、正規化距離與公尺分開。
- **樣本與統計。** 除配對數另報獨立來源、家族、提示詞、生成條件及輸出 hash 數。按原件群組彙整 seed，再按獨立群組做配對重抽樣估計 95% 信賴區間。若同輸出跨原件重複，合併相依群組或改用可識別的新描述重新設計。群組太少只做描述，不外推。
- **主效果。** 建議先以 pilot 訂出最小有效差 δ、可容忍的分項退步、每類損害率及成本上限，寫入不可覆寫的協議。只有主差異區間下界大於 δ、保護指標均符合且無硬違規，才支持多輪晉級。區間跨界列證據不足。開放式語意與灰模盲測仍須另過。
- **分母。** 整次生成無合法返回時 F-score 以零計入 all，距離另報 valid-only 與失敗率。合法早停採實際保留版本。若有合格父場但請求未滿足，分開列幾何品質和需求失敗。誤接受同時除以接受數和總數，沒有接受時前者未定義。
- **獨立保護。** 拒絕非有限值、超預算、非法拓撲與鎖定衝突。已鎖體素不可變，連續表面漂移、接縫、法線、薄壁厚度、自交、缺件與每個家族損害另測。現有三項邊／面檢查不足以證明無自交。不能用平均 utility 抵銷必要條件。
- **負例與故障。** 試空 prompt、極端尺度、錯誤 base SHA、跨切分重複、異常 mask、不可達條件、矛盾深度、零候選、OOM、寫入中斷及雙請求。每個案例核對拒絕原因、輸入未變、歷史與資產引用未被污染。

**預期交付**存於獨立的 `workspace/<run-id>/`。研究報告可收錄至 docs，權重、教師資料和大型中間場留在產物庫。

| 產物草案 | 最少內容 |
|---|---|
| protocol.json、manifest.json | 版本、假設、資料來源與切分、主比較、δ 與護欄、樣本與排除規則、程式與環境 hash |
| trace.jsonl、scores.jsonl | 推理與離線真值分開，透過 run、case、seed、round、parent、candidate hash 關聯 |
| costs.json、failures.jsonl | device、dtype、參數、各段耗時、峰值、重試、失敗、取消、skip 與未測項 |
| report.md、handoff.md | 分組結果、全數樣本索引、負例、盲測、風險與下一步。依 [AGENTS §18](../AGENTS.md) 填版本、日期、父基線、核准範圍、需求、檔案、ADR、命令、結果、品質成本、TEMP、缺口及回退 |

**第一批結案問題**是「在完全相同的候選集合中，第二輪是否存在安全且有意義的改善，而現有推理漏掉了它？」若沒有逐候選證據就保留未知。若答案依家族或表示而異，分組選擇下一項實驗，不把所有問題合成一次大型重訓。
