# GENESIS Lite

[AL-1.3](docs/ARCHITECTURE_LOCK.md) 採方案 G，讓生成、推斷、演化、觀測與學習共用世界語意。規格要求模型規模可配置，跨域共享收益須獨立驗證。[研究順序及下一次 Demo](PROJECT_PLAN.md) 已定義。10M 至 10T 是研究梯級，尚未完成統一模型的尺度驗證。以下入口均為限定研究原型。

**WF3b 整件拉伸**　執行 `bash scripts/studio.sh --pull` 對照原件與放大位移，拖動滑桿觀察合成線彈性載入及卸載。[操作與畫面](docs/STUDIO.md)

**WF3b 三維體積與中截面試片**　執行 `bash scripts/studio.sh --section` 比較三件本機 E4b 原件與薄片應力圖，勾選「三維體積」檢查四面體切面，再勾選「背景格」檢查位移支撐。[操作](docs/STUDIO.md) · [驗證範圍及受力停損](docs/WF3B.md)

**WF3a 單軸載入與卸載**　執行 `bash scripts/studio.sh --axial`，可在無研究權重下重播合成測件。見 [操作](docs/STUDIO.md) 與 [實測界限](docs/WF3A.md)。

**WF2 世界操作驗收**　執行 `bash scripts/studio.sh --world`，需要本機 E4b 產物。見 [操作](docs/STUDIO.md) 與 [證據及限制](docs/WORLD_REVIEW.md)。

**E5 操作驗收**　有本機凍結模型時執行 `bash scripts/studio.sh --review`。見 [雙窗操作與截圖](docs/STUDIO.md) 及 [E2l–E5 實測](docs/G2_SECTIONS.md)。保留供幾何對照。

> 唯一現行架構與路線見 [AL-1.3](docs/ARCHITECTURE_LOCK.md)。下文衝突處已棄用（Deprecated），只供歷史追溯。

從語意或設計圖建立可修改的三維資產，讓相機觀測持續運行的世界。核准主線由功能結構引導有向稀疏幾何，再依物質構成生成分層材質並以物理光照觀測。下一步先驗證 WF3b-5 的夾持與網格誤差，保留 G2 幾何、細節與穿模對照。Python / PyTorch 用於資料、訓練與評測，已部署的模型由 C++17 / ONNX Runtime CPU 執行。超擬真影片、自主演化與商用模型同條件對照仍待驗證。

**[GENESIS Studio PoC v0.1](docs/STUDIO.md)**　已備妥部署包及 Runtime 的 Linux 桌面執行 `bash scripts/studio.sh`，可生成服裝、檢視環形物件及重播局部操作。

## 開始使用

Linux x86-64，已測 Python 3.12、PyTorch 2.7.1+cu126、GTX 1080 Ti。訓練腳本直接使用 `.venv/bin/python`。已設定環境可略過安裝。編譯需 CMake、C++17、VTK、libpng、OpenSSL、ICU、libsodium 與 jsoncpp 開發檔，腳本會檢查 ONNX Runtime 1.20.1 下載摘要。完整環境與版本見 [訓練手冊](TRAINING.md)。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test,geometry,garments,deployment,language]' -c configs/training-constraints.txt
bash scripts/build_runtime.sh
bash scripts/test.sh  # 要求實機 CUDA 時改用 bash scripts/test_cuda.sh
```

下列 C++ 範例可直接測試外部骨架、網格和 GLB 匯出，無須模型。每次使用新路徑。

```bash
mkdir -p workspace
out=$(mktemp -d workspace/rig-XXXXXXXX)
build/runtime/bin/genesis-outfit rig configs/outfit_rig.json "$out/asset"
build/runtime/bin/genesis-check "$out/asset" --sweep
build/runtime/bin/genesis-glb "$out/asset" "$out/rig.glb"
```

## 依工作選擇入口

| 目的 | 入口 |
|---|---|
| 訓練幾何、材質、動作與分鏡，混用資料集與離線蒸餾，匯出部署包 | [四域訓練](docs/NATIVE_TRAINING.md) · [CUDA 與教師](TRAINING.md) |
| 從掃描、深度到可查詢表面，評估多輪精修 | [實物表面](docs/P0_SURFACE.md) · [深度](docs/P0_DEPTH.md) · [分層幾何](docs/P0_LAYERS_PROTOCOL.md) |
| 訓練服飾、由文字或正交設計圖建模、配件增刪與動作 | [資料與權重](docs/GARMENT_DATA.md) · [原生操作](docs/OUTFIT.md) · [碰撞驗證](docs/CONTACT.md) |
| 查驗指標、失敗和歷史對照 | [G2 架構決策](docs/G2_DECISIONS.md) · [服飾實驗設計](docs/P0_WEARABLES_PROTOCOL.md) · [多輪對照](docs/G2_MULTIPASS.md) · [v0.10.1 基準](docs/G2_QUALITY_v0.10.1.md) |
| 接手研發 | [執行指引](AGENTS.md) · [需求](docs/REQUIREMENTS.md) · [研發計畫](PROJECT_PLAN.md) · [版本管理](CONTRIBUTING.md) |

權重、資料集、建置及個人輸出留在本機。`workspace/` 範例需先按對應手冊產生。各專家可獨立訓練和驗證，封裝不代表已證實共同學習收益。歷代 PowerShell、Python 參考世界、分鏡與編輯指令見 [舊版手冊](https://github.com/Yojui-Zhang/GENESIS/blob/4ac6cbd4b8b8f0a39dea0b79dea35afa9fad69d9/README.md)。
