# G2 多輪精修與教師實驗

2026-12-15，MAB-1.1，R02、R13、R14。新硬碟根目錄為 `/home/6T_HDD/GENESIS_Model`。以下路徑均從專案根目錄使用。保留先前實驗，舊 checkpoint 格式 3 仍沿用原行為。

## 同權重逐輪對照

原方法讓候選反覆朝同一個固定預測場移動，第一輪已用盡大部分可接受變化。[舊版報告](../workspace/geometry-nFgRg3Ge/summary.json) 的 1、4、8 輪 IoU 均為 0.637316。

格式 4 先訓練原本兩個粗場，再凍結它們，各自學習全解析度的低秩殘差。兩個網路獨立參數、共用訓練資料，誤差仍可能相關。第一輪只提粗場候選，第二輪起根據上一個被接受的場重新找出正負號交界的 3×3×3 鄰域，限制每次距離場修正幅度為一格。對每個提案套用鎖定遮罩與拓撲檢查，獨立預測的細節場負責所有輪次的評分。低於接受條件就停。校準只使用 val，選出 margin 0，仍需效用嚴格提升超過 1e-7。沒有使用測試目標選候選。

固定原 base.pt、32 生成步、seed 42/43、24³、五個程序家族、60/20/20 分割。20 個測試物件共 40 配對，只有 10 個不同生成條件，同一家族共享提示。各預算使用相同新版精修權重和輸入。精修器從 180,802 增到 404,050 個參數，合計 516,643。預設精修訓練包含粗場 20 epochs 加細節 20 epochs。訓練程序峰值 allocated 156,638,208 bytes，於校準前記錄。

| 最大輪數 | 接受總輪次 | IoU ↑ | F-score ↑ | Chamfer ↓ | 平均精修秒數 |
|---|---:|---:|---:|---:|---:|
| 0 | 0 | .492894 | .750815 | .079193 | — |
| 1 | 40 | .643617 | .854534 | .061582 | .052 |
| 2 | 80 | .707890 | .941536 | .048031 | .100 |
| 4 | 136 | .730581 | .964171 | .045170 | .197 |
| 8 | 164 | .732513 | .965620 | .044822 | .230 |

40 組都接受第二輪，16 組接受超過四輪。第 8 輪預算相對第 1 輪，32 組 F-score 提高，8 組降低，IoU 有 16 組降低。可見四足輪廓與瓶口改善，橢球表面有粗糙化。耗時含候選記錄，排除離線真值評估，測試期間有其他磁碟及編譯工作。多輪有平均增益，但仍需和同容量單次直接預測細節場比較，未證明多輪優於所有單次方法。

[雙視角灰模](../workspace/detail-controlled/comparison.png) · [逐候選結果](../workspace/detail-controlled/evaluation.json) · [訓練與校準](../workspace/detail-controlled/expected.report.json)

```bash
unset PYTHONPATH
d=workspace/geometry-nFgRg3Ge
r=workspace/detail-controlled
out=$(mktemp -d workspace/recheck-XXXXXXXX)
.venv/bin/python -m genesis_lite geometry --deterministic --config configs/train_cuda.json benchmark-ranked --checkpoint "$d/base.pt" --expected "$r/expected.pt" --data "$d/data" --iterations 1 2 4 8 --seeds 42 43 --audit --out "$out/evaluation.json"
.venv/bin/python scripts/geometry_report.py "$out/evaluation.json"
.venv/bin/python scripts/geometry_critic_contact_sheet.py --data "$d/data" --checkpoint "$d/base.pt" --expected "$r/expected.pt" --out "$out/comparison.png"
```

## 公開三維資料

[原始 Khronos glTF 資產](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/6927e3f720516e33929f0361d564a2c075f4b3d2/Models) 在 workspace/public。8 個 GLB 中排除另列商標條款的 AntiqueCamera。其餘 7 個依各自 README 所列 CC0 匯入。保留[來源雜湊](../workspace/public/fields24/sources.json)及[切分](../workspace/public/fields24/manifest.jsonl)。GLB 轉為 Z-up，標準化後體素化並填充封閉區域，可能損失薄壁、空腔及小零件。此路徑只作測試，未要求原始網格水密，不能用來認證碰撞或拓撲真值。

```bash
.venv/bin/python scripts/prepare_public_shapes.py
DATA=workspace/public/fields24 bash scripts/train_geometry.sh
```

[公開資料獨立訓練](../workspace/geometry-gBez3UfX/summary.json) 使用 5 件訓練、魚作驗證、玩具車作測試，共 2 個種子。0、1、2、4、8 輪 F-score 依序為 .3775、.3634、.3845、.3687、.3684。Chamfer 從 .1722 變成 .1793。未證明未見家族泛化。下一步擴充跨作者及家族資料，保留獨立測試集，重新用驗證集校準停止條件。不得按玩具車測試結果直接決定輪數。

## 低顯存三維教師候選

- [TRELLIS.2 官方](https://github.com/microsoft/TRELLIS.2) 列出至少 24 GB。此機 GTX 1080 Ti 只有 11 GiB。
- [oxide-lab 社群 GGUF](https://huggingface.co/oxide-lab/TRELLIS.2-4B-GGUF) 有 Q6_K 7.41 GiB、Q8_0 8.87 GiB。先用專用 trellis2 後端測 512、分階段載入及峰值顯存。檔案大小不能代表執行顯存。發布者報告 Q4_K、Q5_K 有較大拓撲偏差，先只做預覽。需核對 DINOv3 等組件條款及 Pascal 相容性。
- [TripoSR](https://github.com/VAST-AI-Research/TripoSR) 官方列出單圖預設約 6 GB VRAM，程式及權重標示 MIT。適合先做單圖幾何基準。以上三維教師均未在此機下載或驗證，不列入本輪成果。
