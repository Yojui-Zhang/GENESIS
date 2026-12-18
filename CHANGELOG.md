# v0.10.1 — G2 Critic & Continuous Geometry

- Reproduced legacy all-reject issue. Added independent expected-field proposal/critic, validation-only margin calibration, four metric utilities, hard topology/voxel-lock/rollback gates.
- Added optional pairwise learned metric critic (CPU smoke tested; extended training interrupted, not a validated quality candidate).
- Added continuous coordinate detail model, streamed dense extraction, chunked local queries, high-res data and ablations.
- New object registry remains independent from model weights. No non-G2 runtime implementation modified.
- 77 passed, 3 skipped. See G2 quality report; G2 terminal quality remains unmet.

# v0.10.0 — Geometry Generation & Refinement

- MAB-1.1 規格原樣移入，G2 為本次核准工作。
- 可學習 3D SDF codec、latent flow、spatial anchor、可配置 geometry steps 與 residual/critic。
- 獨立參考深度精修與最大體積 hull，region locks、topology gate、不可覆寫幾何 revision、靜態世界資產註冊。
- OBJ 真實/教師資產匯入及 provenance，合成步數矩陣、純文字修正、對照、灰模報告。
- 69 passed / 3 skipped；所有真實模型品質、外部 GPU/physics/render 與終局尚未驗收。詳見 docs/QUALITY_v0.10.0.md。

---

# CHANGELOG

## v0.9.0 — Cinematic Consistency & Appearance

- 新增 `cinema_cli`：A 先生成/驗證獨立分鏡與運動狀態，B 從有雜湊的 capture 輸出影像及光影對照。
- ShotIntent、AABB camera compiler、追蹤鏡頭、smoothstep 關節目標、loop 閉合、固定步長與長時間統計。
- 參數化 lathe UV 網格、獨立碰撞代理、normal maps 切線空間著色、bilinear、UV 對齊、fixed filmic exposure、可選超取樣；mesh broad-phase 與 Release build 修正。
- 新增 v9 中英語意資料、祖先關係評分與分組品質 gate。Qwen 未實測。
- Balanced PBR loss 及 Euler/Heun 消融；區分多種子生成與 reconstruction；保留 checkpoint 結構。
- 51 pass / 3 skip；4s 三鏡頭與 60s 單 hinge、實際 CPU 光影對照。高擬真、外部模型和正式 GPU 驗收未完成。

## v0.8.0 — Spatial Semantics & World-space Materials

- 凍結 v0.5–v0.7 舊版主線，改用 `genesis_lite`；保留原始研究文件及成熟後端介面，不載入舊 byte decoder。
- 新增拓撲無關 registry 幾何摘要、typed Plan、空間 compiler、明確指令文法與神經規劃嚴格驗證。
- Qwen3-8B offline hard-output teacher、Qwen3-0.6B student、LoRA/QLoRA、schema 解碼、資料拒絕紀錄；新增參數—語意 quality gate。外部權重未測。
- 替代 Tiny-SD RGB：8-channel 真實 PBR、latent codec、rectified flow、共用 World Encoder/registry ranking 聯合梯度。新增訓練及 held-out material evaluation。
- MuJoCo MJCF 與 Mitsuba path-tracing adapter，reference 只作預覽/單測；外部後端實機未測。
- 追加式事件、keyframe、branch、region ID、SQLite journal；原子材質提交、跨視角重用、獨立光源配置。
- 情緒專家與能量/鄰近事件/意圖/馬達閉環；仍為 rule policy，不是已訓練的自主策略。
- 刪除同步 leaf-hook 搬運，支援動態 stage 預算、microbatch、標準 Accelerate offload 及可選 4-bit。
- 36 passed / 3 skipped（CPU；兩個外部後端與 CUDA 未測）。未通過超擬真與真實神經語意的最終驗收。詳細見 `docs/TEST_RESULTS.txt`。
