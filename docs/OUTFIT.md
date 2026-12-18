# 可調整裝備與穿模驗證

## ADR-W06 / IDEA-W06　剛體樹到測試資產

G2、G4、W1、W2、R03–05。只控制關節角無法保證實際表面沒有穿模。假設讓載入的剛體樹帶動幾何及配件，配合 W1 區間檢查，可為衣物和身體的動態驗收建立對照。此為 TEMP 的工程測試人偶。手臂、頭、腿等各段有獨立封閉曲面，關節刻意留間距。替換條件是有連續蒙皮、真實跨體型與布料形變資料、可驗證的接觸後端。穿透則拒絕動作，保留原版。

```bash
bash scripts/build_runtime.sh
mkdir -p workspace/wardrobe
printf '%s\n' '{"head":0.55,"left_forearm":-0.38,"right_forearm":-0.24,"right_arm":0.13}' >workspace/wardrobe/wave.json
build/runtime/bin/genesis-outfit rig configs/outfit_rig.json workspace/wardrobe/pose workspace/wardrobe/wave.json
build/runtime/bin/genesis-check workspace/wardrobe/pose --sweep
build/runtime/bin/genesis-glb workspace/wardrobe/pose workspace/wardrobe/pose.glb
```

* `outfit-rig-v1` 採公尺、Z 向上、正面朝 −Y、右視相機位於 +X。links 順序要求父節點在前，ID 唯一。每個 profile 沿 axis 擠出若干環，reference 在正交平面的投影為局部 +X。rings 每列依序為高度、X 半徑、Y 半徑、Y 偏移、X 偏移、調色盤索引。origin 與 joint 的世界座標依靜止姿勢定義。旋轉採弧度，套用祖先及本關節變換。sockets 描述配件的父節點與起始位置。外部檔案可以改變連接關係、段數與形狀，不改模型權重。
* `outfit-asset-v1` 紀錄靜止網格與顏色各自的 SHA-256、頂點與面範圍、親子關係、角度、材質粗糙與金屬度、實際輸出檔摘要及 [驗收報告](CONTACT.md)。OBJ 為套用姿勢後的世界座標。GLB 保存分件、局部座標、關節樞紐、可編輯節點和線性頂點色。此模式不包含 glTF skin、骨骼權重及物理求解。任何檔案摘要是完整性檢查，沒有身分簽章。
* 對照用 Aster 14 個部件，加入肩肘關節外殼後 11,316 點、22,576 面。範例掃過 91 對、309 個姿勢探測，無穿透。左臂 0.65 rad 碰撞軀幹則拒絕。Blender 4.5.18 離線載入、保存再讀，核對節點、樞紐、顏色屬性、面數與所有世界座標，最大近鄰誤差 2.47×10⁻⁷ m 以內。測試檔 `tests/test_outfit_rig.py` 另改成未見的兩節試件、錯誤索引與受損顏色。剛體測試不能證明角色造型品質或骨架泛化。

## G3 觀察工具

```bash
build/runtime/bin/genesis-outfit render workspace/wardrobe/pose workspace/wardrobe/full.png --size 896 --yaw 25
build/runtime/bin/genesis-outfit render workspace/wardrobe/pose workspace/wardrobe/close.png --size 768 --pitch 0 --yaw -16 --height 1.43 --span .74 --dark --light-yaw 32
```

同一版資產可切換正交相機 yaw、pitch、中心高度及視野高（公尺），調光源的 yaw、pitch（角度）、曝光倍數、`--gray` 灰模、`--dark` 深色背景、`--alpha` 透明或 `--aa 1|2|3` 超採樣。上限 3072 像素且內部邊長不得超過 4096。C++ CPU 預覽以實際三角形光柵化、頂點法線、陰影貼圖、螢幕空間遮蔽與簡化著色輸出。背景接地陰影為工作室示意，沒有物理驗證。以保留資產雜湊、換光不動輪廓及換鏡頭改變投影為工程驗收。正式 M1 仍需量測材質、重打光、跨視角持久性與感知品質。
