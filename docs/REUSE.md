# 成熟架構與共享運算研究

## R0 候選盤點

依 [AL-1.3 §5.4](ARCHITECTURE_LOCK.md)。以下是候選層級的初審。導入前鎖定版本、清單摘要、依賴及資料權利，未驗項不得轉為正式依賴。

| 責任與現有入口 | 優先比較 | 缺口 |
|---|---|---|
| G1 language.py、materials.WorldEncoder | [Qwen3 Embedding](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B)（模型卡 Apache-2.0），離線語意對照 | 檢索相似度不保證部件、方向及編輯意圖正確 |
| G2 gre/layers/global_forms.ShapeFlow、native/runtime/sections.cpp | [TRELLIS.2](https://github.com/microsoft/TRELLIS.2)（主程式與模型 MIT，部分依賴另計），先驗 O-Voxel 往返，再比較生成 | 原 OBJ 填實路徑會丟開放面，不能用其結果代替薄片比較。官方 24GB 路徑本機未驗 |
| G3 materials.LatentMaterial | 同一 O-Voxel 表面屬性與 [Diffusers](https://github.com/huggingface/diffusers)（程式 Apache-2.0）組件基準 | 須保留部件、物質與光照分離，另驗模型授權 |
| G4 world/mujoco_backend.py、原生接觸核心 | [MuJoCo](https://github.com/google-deepmind/mujoco)（Apache-2.0）求解器 | 比較接觸與誤差，保留獨立掃掠檢查 |
| G5、情緒及記憶 | [V-JEPA 2](https://github.com/facebookresearch/vjepa2) 動作條件預測（程式 MIT / Apache-2.0，權重另審） | 遮擋、私有信念、時間及介入預測需獨驗，情緒可獨立更新 |

## R0 第一輪預登記

基準 67ac3ab。使用 configs/studio_sections.sha256 凍結的 CPU ONNX 模型。僅限 G2 截面原件優先的請求內重用。種子 17/29/43、1.15 格銷，另測 17 的一次限額及過大銷拒絕。以既有執行檔、共用 ORT 池禁用結果重用、共池啟用結果重用比較，每格三次，記錄總時間、先驗次數、檔案與收據。至少一件重算由兩次降為一次，所有非資源非計時欄位與產物逐位元相同。線程及共享額度畸形須拒絕，低額度須重算，不能改判。單執行緒另核對。編譯及回歸各 300 s、RSS 4 GiB、產物 128 MiB。失敗保留舊版，不宣稱端到端提速。未測跨請求、GPU、跨專家及多機。

## R0 第一輪結果 · 限定通過

預登記 8575568，實作 44b2a00。工作區凍結基準 67ac3ab 的執行檔備份 workspace/reuse/r0-0wiXQ8OQ/baseline（SHA-256 f8473f4238dca0cee1aa4131f9aee2e6bc2516fe43af913a45ca25812f751767）。執行 `bash scripts/build_sections.sh` 後以 `.venv/bin/python -E scripts/test_section_reuse.py` 比對共池重算與重用，另可在末尾加上可信的本機舊版執行檔路徑重現第三組。需本機 Studio E5 研究資產。建置 4.72 s、303612 KiB，三組回歸 6.28 s、35064 KiB。workspace/reuse/sections-yl3anhwx/index.json SHA-256 481930bf80137750d477fcbc47d5421aae8014ef4a47bdf16d60626878f416d0。

| 路徑 | 15 次請求先驗前向數 | 回執時間合計 ms | 中位 ms | 最高 RSS KiB |
|---|---:|---:|---:|---:|
| 修改前 | 未計數 | 1438.26 | 85.85 | 34660 |
| 共池、禁重用 | 21 | 1483.12 | 88.24 | 34804 |
| 共池、可重用 | 15 | 1497.95 | 90.07 | 34280 |

- 五案例三組各三次，另有五次單執行緒和五次不足額度，共 55 次，狀態、非資源非計時欄位及幾何檔案一致。四個非法設定拒絕且無提交。另跑 `bash scripts/test.sh tests/test_sections_native.py tests/test_sections.py` 17 passed。少 6 次先驗前向，沒有實證端到端加速或穩定記憶體節省。
- 僅 genesis-sections 進程共用 ORT 工作池。GENESIS_ORT_THREADS 預設 2，範圍 1–128。GENESIS_SHARED_BYTES 預設 65536，範圍 0–1073741824。原件優先且可能重試才預留 55296 bytes FP32 原場。低於此額度時重算，設 0 可停用。複製後再補強外壁，每次重驗接觸，共用既有三角形測試額度。report.json 的 execution 列出使用量。額度只含保留的結果資料，不含副本、ORT、VTK 或整體 RSS。共享限單請求，未做跨進程、GPU、G1–G5 全域排程。
- R1 優先補同題對照。本機 models/TripoSR/native.json 記錄 stabilityai/TripoSR revision 5b521936b01fbe1890f6f9baed0254ab6351c04a。MIT 檔案存在，model.safetensors 實算 SHA-256 f72bb520b8b1a5639600ac818496f22d6ccb3b42d3942412bd1e2375ef780a2b 與本機清單一致，已有 native/teachers/sr.cpp。仍須核對上游來源、輸入及教師輸出用途，密度場不得當公尺 SDF。models/TripoSG/vae 僅有 config.json，未確認完整可執行。未匯入任何新權重。G1 的本機 Qwen3 資料夾不證明具備 Embedding 版；G3 本機 deploy 有 conditions、appearance、velocity、decode、timeline ONNX，檔案存在不代表已共享。G4/G5 未驗權重升級。R1 應先分開單圖重建、幾何 codec 及條件生成，不能把不同輸入的分數混排。

## R1a · G2 區域前饋源碼整合

預先限定為工程驗證。來源為本機 transformers 4.57.6 的 models/dinov2/modeling_dinov2.py，SHA-256 e1376e0decc4cf3fd60042a17464a4118f1802a4e1ca2af4496c211fabb6d34b，[Apache-2.0](../third_party/transformers/LICENSE)。取 Dinov2SwiGLUFFN、Dinov2LayerScale 和 Dinov2Layer 第二殘差，改成 FormFlow 既有 64 個區域的可選前饋，倍率 4，通道增益初值 0。此單元學習每區域內的通道組合，跨區域仍由原注意力負責。無上游模型、權重或新執行期。尚未完成生成主幹比較。

CPU 兩執行緒，寬 16，種子 17、29、43，合成張量同輸入同基礎參數。啟用非零輸出頭避免零解。初始須完全相同，增益及啟動後各層梯度有限且非零，舊新設定可還原，錯配拒絕。非零增益 ONNX CPU 對 PyTorch 絕對及相對容差各 1e-5。任一失敗停止升級。無資料集、無訓練品質推論。R1b 須另封存來源分組、成本與門檻後才可訓練。

結果見 [測試](../tests/test_region_swiglu.py)。三種子均通過初始基礎參數、CPU 後續亂數、非零頭輸出等價、梯度、還原及 batch 1 ONNX Runtime CPU 比對。以手動增益 0.1 驗證啟用分支。搭配 shape_codec、compare_forms 共 10 passed，6 個匯出警告涉及舊版匯出器與 GroupNorm 追蹤。未測動態批次、C++ 整包、實際幾何品質或速度。訓練入口 scripts/train_forms.py 使用 patch codec、--fine、--region-attention，僅候選另加 --region-swiglu。選項預設關閉。初始化隔離限既有 CPU 建模再移到裝置流程。

## R1b 與 G5 隔離研究

[R1b](R1B.md) 已完成資料稽核、三種子配對短跑、續訓及四版原生整包核對，均未達長訓門檻。保留注意力及原部署，未開封新留出。TRELLIS.2 調制區塊已可獨立停用。後續速度主幹對照見 R1d，O-Voxel 及品質仍待驗。[G5 C1–C2](COGNITION.md) 已實測個體記憶，陌生拒答與干擾下可用性未同時成立，原生精度未達標。兩者不改 AL-1.3。

### 各域如何運用這次判斷

| 域 | 可拆解入口與同題驗證 | 本輪狀態 |
|---|---|---|
| G1 | 先用既有 language.py 與 WorldEncoder 作對照，驗語句改寫、指代、未見功能組合及錯配。檢索嵌入不能代替精確關係 | 未改模型 |
| G2 | FormFlow 同一條件摘要供原區域及新調制分支使用，獨立檢查學習、原生與失敗路徑 | 實作可停用，無升級 |
| G3 | [TRELLIS.2 的 O-Voxel 與 PBR](https://github.com/microsoft/TRELLIS.2) 先評估表面屬性索引及插值。以 [LatentMaterial](../genesis_lite/materials.py) 既有八通道為基準，固定幾何與部件 ID，跨光照、視角及未見材質測法線、固有色、粗糙、金屬、接縫與記憶體。只重用同一靜止表面映射，物性與光照另算。拒絕跨層混值及鎖區漂移 | 尚缺成對真實材質及獨立授權核對，不搬入管線 |
| G4 | MuJoCo、FlyGym 先量感測與動作轉換、腳滑、接觸及重播。直接重用已驗證數值後端，獨立掃掠把關 | 未作新身體實驗 |
| G5 | 重用訓練、匯出、ORT 與內容尋址，讓個體歷史獨立於權重。情緒專家另行更新 | 合成回憶部分有效，無行為發布 |

同一執行域先核算必要因果與硬驗證，再安排研究及觀測。共用參數必須有獨立、斷梯度、錯配與負遷移對照。共享前向另以禁重用、依賴改變與逐值一致驗算。R0 的進程工作池與本輪序列測試均不足以證明全域資源管理。[R1c–d](R1CD.md) 已完成主幹比較，早期損失退步。[R2a](R2.md) 證實材質索引無法唯一定位表面，R2b 原生雙層與共享重算對照通過，僅限已指定身份的靜止面心。R2c 沿用 Trimesh 與作者 GLB 對應，六件五通道核對通過，ToyCar 未知。R2d 取作者切線回放，WaterBottle 混合手性，拒絕整件，R2e 逐面模式通過隔離對照，缺烘焙證據暫不採用 MikkTSpace。R2f 六節點串流減少 32 MiB 邏輯讀取，限相鄰成對重用。[R3a–b](R3.md) 投影重用結果一致，未證整體加速。共享主幹降低參數量但幾何退步，維持獨立。依 §5.5 與 §6，終局以同版、同身份、跨域未見組合與離屏反事實聯測。
