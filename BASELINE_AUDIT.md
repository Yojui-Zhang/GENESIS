# GENESIS — v0.9.0 基線審查與需求追溯

版本 MAB-1.1｜2026-12-15｜對應 [原始需求](docs/REQUIREMENTS.md)。這是架構盤點，不是新程式版本。本次核對現存 v0.9.0 ZIP、解壓後原始碼、歷代 Agent 規劃、v0.9.0 品質報告及既有測試紀錄；未重新執行測試、未載入模型、未修改原始碼。

## 1. 歷代決策與流失風險

| 版本 | 有價值的累積 | 目前處置 |
|---|---|---|
| v0.1–0.3 | 世界先於觀測、物件自主、因果延遲具體化、成熟後端與風險優先 | 保留願景，技術重新驗證 |
| v0.4 | 統一異質專家、強教師蒸餾、共享知識與選擇性執行 | 保留終局；同 checkpoint 不算聯合模型 |
| v0.5–0.6 | 訓練/推理同工程、動態資源、外部生物規則、變長生成、獨立情緒、環境與光源 | 保留能力，固定 slots/legacy 路徑退役 |
| v0.7 | Registry pointer、結構化生成、IK、Mesh/UV/SDF、蒙皮、C++、代理 | 保留接口與已測基礎；非完整幾何/動作/自治 |
| v0.8 | 空間摘要、預訓練語意學生、PBR flow、事件日誌、成熟後端 adapter、部分共享梯度 | 方法可替換，正式外部後端及真實資料仍未驗收 |
| v0.9 | 雙軌品質、分鏡、固定世界 capture、Normal map、材質消融、長時間參考測試 | 保留可分離評估；避免將程序化建模當生成式建模 |
| MAB-1.1 | 最新 M1/M2、G1–G5、R01–R15、GRE 優先與成果導向技術突破 | 作為唯一現行總綱；舊文件作歷史 |

## 2. 實際程式責任與缺口

| 檔案／符號 | 現行責任 | 問題及建議處置 |
|---|---|---|
| `genesis_lite/detail.py: lathe, studio_catalog` | 程序化旋轉曲面與資產 | G2 缺生成、critic、反覆精修；segments 不是生成步數。保留作比較及 fixture。 |
| `planning.py: Plan, Group, summary, compile_plan`、`language.py: LanguageModel, train_lora, distill` | 物件類型、幾何摘要、空間編譯、語意訓練接口 | G1 真實語意未測；G2 仍依賴 registry；長劇情／事件需擴展契約而非直接寫入物理。 |
| `materials.py: WorldEncoder, NativeModel, LatentMaterial`、`training.py: train_native` | 八通道材質與 registry ranking 的部分共享模型 | G3 真實資料不足；沒有 GRE；不把 Appearance Steps 當 Geometry Steps。 |
| `runtime.py: Runtime.__init__, generate, material, event, ik` | 模型調度、世界驗證、資產提交、外部情緒事件及 IK | Runtime 直接建立 ReferenceGeometry，geometry DI 尚不完整；新增 GRE 時先定義 candidate/asset commit 邊界，不直接擴大 Runtime 的職責。emotion event 由顯式入口更新，沒有完整物理事件自動驅動代理內部狀態閉環。 |
| `world/contracts.py`, `world/registry.py`, `world/geometry.py`, `world/mesh.py`, `world/sdf.py` | 世界與外部規則契約、可觀測幾何 | G2/G4 要保留任意拓撲、資產 revision、碰撞和視覺對齊；新表示不一定需 Mesh，但需可測量、可編輯、可互動。 |
| `world/articulated.py`, `world/mujoco_backend.py`, `world/motion.py` | 參考關節物理、候選 MuJoCo adapter、時間動作 | G4 自然運動與完整材料交互未達成。成熟後端先作強基準，若有根本能力缺口允許新求解器或混合算法。 |
| `world/render.py`, `world/pathtrace.py`, `world/shading.py`, `world/tonemap.py`, `native/mesh.cpp` | 預覽、候選 path tracing、表面著色、局部 C++ 求交 | G3 未達超擬真；正式渲染、神經外觀、複雜皮膚與光影需實測；不以原生語言或 shader 數量代替畫質。 |
| `cinema.py`, `shot_planning.py`, `cinema_render.py`, `cinema_cli.py` | 分鏡、動作、capture、光影獨立觀測 | 保留 A/B 分界；構圖 AABB 不含完整遮擋與美學；capture 目前全量 JSONL 不適合無界長世界。 |
| `emotion.py`, `world/autonomy.py` | 獨立 emotion 蒸餾、有限代理策略 | G5 尚無學習式完整策略、多物件語意交流與持久關係；物理事件須轉為可感知事件，而非全知腳本。 |
| `world/journal.py`, `world/timeline.py` | SQLite 追加事件、快照、分支 | `save_journal` 仍呼叫 `timeline.dump()` 並掃描全部事件、keyframe；`read_journal` 全量載入。追加式資料庫不等於增量 RAM/IO，後續需實測並改善。 |
| `memory.py`, `config.py` | 動態預算、裝置與訓練／推理設定 | GPU 尚未驗證；容量、budget 不作終局硬限制。不得回到同步 leaf hooks 作預設。 |
| `benchmark.py`, `semantic_v9.py`, `quality.py`, `tests/` | 評估、合成資料及回歸 | 分開規則、神經、真實資料、物理、感知品質。`QUALITY_v0.9.0.md` 中各數值為候選工程門檻，不是官方 scaling law。 |

## 3. 下一版範圍與變更控制

v0.10.x 的核准主線是 G2（舊稱 G1）自主幾何生成與迭代精修。優先新增可訓練 GRE、幾何表示與多視角 critic、可配置生成與精修次數、鎖定與回退、真實資產資料/教師接口，以及灰模和 step 消融。先審核既有契約，再依實際需要新增或調整模組。不要求立即一次搬動全部目錄或改造 G1/G3/G4/G5。保持推理前可載入外部形態、無固定物件槽、獨立情緒、獨立環境/光源、動態記憶體、事件持久化及雙軌測試。不要將新的方法升格為硬目標。

重要邊界測試：空 prompt、未知 registry、無效或極端尺度、空/退化/自交網格、拓撲改變、局部鎖定衝突、不可達精修、相同 seed 重播、預算不足、取消/例外時資產回退、多觀測者版本衝突、材質與碰撞代理失配。新功能須明確區分實作、真實測試、限制及待驗證。

## 4. 基線證據與阻塞

歷史 `docs/TEST_RESULTS_v0.9.0.txt` 記載 51 passed、3 skipped（MuJoCo、Mitsuba、CUDA）；`docs/QUALITY_v0.9.0.md` 記載 4 秒/60 秒受控參考場景及 32 組合成 PBR 消融。神經語意真實品質、超擬真比較、通用動作及多代理自主閉環仍未有驗收證據。本次不將歷史結果冒充重跑結果；下一版開始先重現基線。未取得閉源對照模型內部資源數字，不預設其參數或 FLOPs。硬目標與技術突破政策均見主檔。
