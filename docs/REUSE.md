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
