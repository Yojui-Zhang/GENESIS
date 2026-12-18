# G2 外部教師與真實資產（METHOD，可替換）

核對日期：2026-12-15（Asia/Taipei）。不內附權重、資料或教師程式。本輪實際訓練完全使用程序化資產，沒有執行外部教師蒸餾。

| 候選 | 選擇原因 | 來源與使用條件 |
|---|---|---|
| Microsoft TRELLIS.2 | 首選外部 image-to-3D 教師與高精度稀疏表示基準；模型與程式 README 標示 MIT | https://github.com/microsoft/TRELLIS.2 ，https://github.com/microsoft/TRELLIS.2/blob/main/LICENSE 。其渲染依賴另有授權；下載時鎖定 commit/model revision，審查依賴與輸入資產權利。 |
| Tencent Hunyuan3D-2.1 | Shape/PBR 分離的備選基準 | https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE 。專屬 Community License，不直接視為 MIT 或無限制蒸餾權。 |
| Objaverse | 真實網格來源候選 | https://huggingface.co/datasets/allenai/objaverse 。資料集與每個物件授權不同；僅匯入經個別審核、允許目標用途的資產。 |

使用路徑：在教師環境生成合法參考圖的三維輸出，匯出三角化且閉合的 OBJ（教師不需在正式推理時存在）。`geometry import-obj` 讀取靜態 OBJ，標準化為 [-1,1] 立方體內最長邊 1.5，voxelized/fill 取得離散 SDF；不保留原比例的公尺單位、UV、紋理或骨架。輸入若非 watertight 會拒絕；薄表面、開口非閉合 mesh、衣物與毛髮必須後續採其他表示。教師軌跡不可憑空補造。

每筆 metadata JSON：
```json
{"id":"teacher_asset_001","prompt":"a detailed ceramic vessel","source":"https://example.invalid/source-record","license":"replace with verified license","revision":"replace with actual teacher revision and seed","family":"vessel","split":"train"}
```
`source`、`license`、`revision` 必須換成真實來源。程式只檢查存在及 manifest 內容，不會自動證明合法授權。訓練前以原始資產、近似重複、作者/來源群組及拓撲做分割；目前自動檢查跨 split 完全相同 field SHA，尚無近似重複判定。以同一教師與原始資產 ID 保留原始 OBJ/高解析度場。禁止將合成資料品質代替真實教師品質。現版只具輸出資料蒸餾接口，尚無直接 TRELLIS.2 API、logits/latent 或軌跡蒸餾。
