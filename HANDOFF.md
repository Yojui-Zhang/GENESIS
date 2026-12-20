# GENESIS 新對話交接 · R1a → R1b

先讀 [工作規範](AGENTS.md)、[AL-1.3 §5–6](docs/ARCHITECTURE_LOCK.md)、[需求](docs/REQUIREMENTS.md)、[計畫首表](PROJECT_PLAN.md)、[R0–R1 實驗](docs/REUSE.md) 與 [驗證規範](CONTRIBUTING.md)。本文件為進度索引，架構以 AL-1.3 方案 G 為準。

## 復原工作位置

- 先執行 `git status -sb`、`git log -4 --oneline`、`git diff --stat`。R0 基準 291ef2e，工作池與先驗共享 44b2a00。遠端核對用 `git ls-remote origin refs/heads/main`。若 HEAD 仍在 291ef2e，先確認下列 R1a 檔案在工作區，保留未追蹤檔案，核對後分段提交及推送。新對話若換機，先確認這些變更已同步。
- 發起人要求拆解成熟源碼並合入 GENESIS，外部模型僅對照。新增終局泛化要求見 docs/ARCHITECTURE_LOCK.md §5.5，PROJECT_PLAN.md 首表與 docs/REUSE.md 已同步。M1/M2 及 §6 維持。R0 僅驗證單請求 G2 先驗前向 21 → 15，尚無整體加速、跨專家共享收益或全域資源調度證據。
- R1a 已將本機 Transformers 的通道前饋與增益合入 genesis_lite/gre/layers/forms.py，授權 third_party/transformers/LICENSE。scripts/train_forms.py 增加 --region-swiglu，預設關閉即可回到原基準。未覆寫權重。TRELLIS 上游原始碼下載因自動審批額度未執行，未納入該來源。前饋單元不代表整個生成主幹已完成拆解。
- 重跑 `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 bash scripts/test.sh tests/test_region_swiglu.py tests/test_shape_codec.py tests/test_compare_forms.py`。10 passed，6 warnings。三種子是合成張量工程測試。未執行資料訓練、C++ 整包推理或品質驗收。

## 下一步 R1b

1. 先盤點實際 patch codec、粗細 manifest、留出家族、來源衍生關係及歷史調參使用情況。從 scripts/train_forms.py 的 source、subset、indices、digest 與 resume 檢查對齊。已有測試集若參與選型須另留盲測。缺可信留出則先補切分，禁止宣稱泛化。
2. 先記錄樣本數、基準、品質與成本門檻、實際可用裝置、停損及不可覆寫輸出路徑。固定 codec、條件、樣本順序、噪聲、更新數，配對 17、29、43。比較原注意力與新增前饋，另控制參數量或運算量，分辨容量與架構效益。先做短跑及還原，再決定完整訓練。
3. 分報同分布、未見組合、整族留出及域外拒絕，保留所有失敗。比較形狀、薄片、接縫、拓撲、鎖區、接觸及資源，另透過 scripts/export_native.py 驗 C++ 端到端一致性。無收益保留原設定。R1 仍需成熟生成主幹同題比較。R2–R6 依計畫，Phase 4 第八輪延遲補驗排 R4，不自動恢復舊 B 系列。
4. 不把單域通過推論為最終模型通過。凍結發布版後同一身份跨 G1–G5 做生成、世界演變、重拍和反事實聯測。報最差組、未知及負遷移。

## 可直接貼入新對話

請讀 HANDOFF.md 和其引用規範，先確認本機與 GitHub 同步狀態，保留現有進度，依 AL-1.3 §5.5 接續 R1b。先檢查資料血緣和封存對照，再進行有成本上限的配對驗證，分開報告工程相容、原生運行及實際泛化。
