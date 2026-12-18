# W1 穿模與接觸檢驗

2026-12-18，MAB-1.1 與 [W1–W3](P0_WEARABLES_PROTOCOL.md) 增補。C++17 實作見 [contact.cpp](../native/runtime/contact.cpp)、[contact_tree.hpp](../native/runtime/contact_tree.hpp)。適用於封閉可定向三角網格和逐關節角度線性插值的剛體樹。

## 使用

```bash
bash scripts/build_runtime.sh
build/runtime/bin/genesis-check ASSET_DIR
build/runtime/bin/genesis-check ASSET_DIR --sweep --max-depth 12 --max-probes 4096
build/runtime/bin/genesis-check ASSET_DIR --from previous-angles.json --clearance 0.001
build/runtime/bin/genesis-assemble MANIFEST.json NEW_DIR --joints target.json --sweep --strict
build/runtime/bin/genesis-run MODEL_DIR "花瓶" NEW_DIR --strict
```

ASSET_DIR 內須有原生 mesh.obj 與 report.json。單一網格只測自交。對不同物件或各部位，以 `links` 逐項給出唯一 `id`、`role`、從 0 起的 `first_vertex`、`vertices`、`first_face`、`faces`，各片段必須連續、不重疊，完整覆蓋檔案。關節可有 parent 與 joint，轉軸、樞紐及角度限制使用 rest 世界座標和弧度，目標角由 pose 給定。多個 root 可代表多件物件。單位依 report 的 meters_per_unit，未提供則不換算毫米。

- `genesis-check` 輸出 JSON。退出碼 0 表示在宣告範圍內通過，1 表示輸入錯誤或網格非法，2 表示自交或穿透，3 表示無法確認。--sweep 從零角度到目標，--from 可指定起始角度。分離間距以網格單位指定，預設 0。要求正間距卻無法證明時拒絕通過。
- `genesis-assemble` 與 `genesis-run` 內建檢查，後者只對生成的靜態本體檢查。研究時可保存 diagnostic_only 候選。加 --strict 則未通過也不發布目錄。GLB 匯出對已標記的失敗者預設拒絕，--diagnostic 可明確輸出診斷用副本，舊資產未檢查時標記 UNVERIFIED。模型的顏色或渲染結果不參與碰撞判定。
- 幾何優先於骨架代理。BVH 排除遠離的三角形，分離軸檢查相交，再以面內截線、共面方向、內外射線與最近表面區分接觸和穿透。每個連通分量另取樣，涵蓋完全包含。內部見證深度是抽樣下界，零不保證相交體積為零。相切表面可通過，接觸密集且樣本不足時回報 UNVERIFIED。嚴格相交會直接拒絕，不因配飾與身體具有父子關係而豁免。
- 區間判斷對兩個部件消去共同的上游剛體運動。各剩餘轉軸的角度變化乘上到最遠頂點的保守力臂，相加得到位移上界。中點三角面投影間隙大於區間兩側可移動量及指定間距即排除該區間，其餘遞迴二分。端點有交集可提前失敗，見證時間 t 屬 [0,1]，不保證是首次接觸時間。預算不足或碰撞界線無法排除時，禁止宣稱全程通過。
- 浮點容差、相鄰面的共同頂點、極小交疊、非正規嵌套、姿態路徑不確定性仍有限制。開口布料不可套用封閉實體的奇偶判斷。未驗證可變形布料、自主動作、剛體以外的移動、接觸力、摩擦或長時穩定。

## 驗證

```bash
.venv/bin/python -m pytest -q tests/test_contact_native.py
.venv/bin/python scripts/verify_contacts.py workspace/p3/hinges2.json
bash scripts/test_runtime.sh workspace/production-wtjButX4
```

12 個已知答案測試包含相切、穿透、空腔、完全包含、無頂點落入的交叉、夾點、自交、開口、檢查預算和只在中間角度穿過的負例。原生 v1 權重、全鎖、60 幀分鏡與受損權重拒絕回歸通過。

[逐件結果](results_wearables/hinges.json) 來自 [notjustchairs.ai，Articulated Hinge Objects: Sim-Verified 3D](https://huggingface.co/datasets/leejason2025/njc-articulated-hinge)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，轉換為先前 local24 雙部件重建和重放，非原資產質量評分。使用已開封的 15 件診斷集，原網格大部分有開口。每次重建比對前次網格雜湊，與既有 libigl/CGAL 相交面對比較，完整區間重新檢查嚴格發布模式。

| 姿勢 | 通過 | 穿透 | 未驗證 | 表面相交面對數同 CGAL |
|---|---:|---:|---:|---:|
| 閉合 | 8 | 7 | 0 | 15/15 |
| 半開 | 10 | 5 | 0 | 15/15 |
| 全開 | 8 | 7 | 0 | 15/15 |
| 整段 | 4 | 11 | 0 | 無連續真值 |

初版長區間列舉太多候選，4 件用完 2.5 億次檢查上限，改為分離靜態與區間查詢，遠距離候選首個未排除即細分。最終 15 件合計檢查約 7.33 秒，單件中位約 429 ms，組裝行程含檢查峰值最高 74,372 KiB。在此批次通過的區間查詢用了 71、115、239、331 次姿態探測。全組 11 件仍須修正，不能因偵測器找到問題而認定生成品質達標。
